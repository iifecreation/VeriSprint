"""One versioned verdict contract (Phase 8, ADR-0013).

Before the contract, the same stored verdicts gave different answers on different surfaces:
- **coverage:** verified + ½·partial on the project page and in push alerts, verified only in the overview;
- **review:** a v2 verdict flagged for review was in the review queue but "no review needed" in the API, and MCP
  never looked;
- **ties:** two verdicts with the same timestamp were both counted by the overview.

These tests read one project through every surface and require the same answer from all of them.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from conftest import unique_int
from httpx import ASGITransport, AsyncClient

from app.auth.security import create_access_token, hash_api_token
from app.db.models import AssuranceProject, ProjectRequirement, RequirementVerification, User, UserRole
from app.delivery_overview import build_overview
from app.main import app
from app.mcp_server import get_verification, list_gaps, list_requirements
from app.regression_diff import compute_regression_diff
from app.verification import contract


# --- the contract itself ---------------------------------------------------------------------------------------------
def test_coverage_counts_verified_only_and_unknown_statuses_as_not_checked():
    cov = contract.coverage(["verified", "partial", "partial", "missing", None, "pending", "not_assessed", "weird"])
    assert cov.total == 8 and cov.counts["verified"] == 1 and cov.counts["not_checked"] == 4
    assert cov.coverage_pct == 12.5                     # 1/8, not (1 + 2 x 0.5)/8
    assert contract.coverage([]).coverage_pct == 0.0
    assert contract.canonical_status("blocked") == "inconclusive"
    assert contract.canonical_status("approved") == "not_checked"     # never mistaken for verified


def _row(status, *, engine="3.0.0-alpha.1", method="static_diff_v3", details=None, at=None, rid=None):
    return SimpleNamespace(id=rid or uuid4(), requirement_id="R", status=status, engine_version=engine, method=method,
                           verdict_details_json=details or {}, verified_at=at or datetime(2026, 12, 1, tzinfo=UTC))


def test_review_and_approval_follow_the_engine_flag_for_every_engine():
    v2 = contract.view(_row("verified", engine="2.0.0-alpha.1", details={"needs_human_review": True}))
    assert v2.needs_human_review and v2.requires_human_approval and v2.evidence_level == "unassessed"
    blocked = contract.view(_row("inconclusive", details={"status": "blocked"}))
    assert blocked.needs_human_review and blocked.status == "inconclusive"
    manual = contract.view(_row("verified", method="manual", details={"needs_human_review": True}))
    assert not manual.needs_human_review and not manual.requires_human_approval
    static = contract.view(_row("verified", details={"evidence_level": "static"}))
    assert static.verified_basis == "implementation" and static.status_label == "Verified (implementation only)"
    assert contract.view(None).status == "not_checked" and contract.view(None).requires_human_approval
    assert {contract.view(None).contract_version, v2.enforcement} == {contract.CONTRACT_VERSION, "advisory"}


def test_latest_is_deterministic_and_a_tie_goes_to_the_human_decision():
    at = datetime(2026, 12, 1, tzinfo=UTC)
    engine = _row("verified", at=at)
    human = _row("partial", method="manual", at=at)
    older = _row("missing", at=at - timedelta(days=1))
    for order in ([engine, human, older], [older, human, engine]):
        assert contract.latest_by_requirement(order)["R"] is human


def test_regression_coverage_is_recomputed_so_a_definition_change_is_not_a_drop():
    old = SimpleNamespace(readiness_status="ready_static_only", coverage_pct=75.0,   # stored as verified + ½·partial
                          requirement_statuses_json={"A": "verified", "B": "partial"}, finding_keys_json=[])
    new = SimpleNamespace(readiness_status="ready_static_only", coverage_pct=50.0,
                          requirement_statuses_json={"A": "verified", "B": "partial"}, finding_keys_json=[])
    d = compute_regression_diff(old, new)
    assert d.coverage_delta_pct == 0.0 and not d.has_regression


# --- every surface agrees --------------------------------------------------------------------------------------------
@pytest.fixture
async def project(db, workspace, repo):
    token = f"mcp-{uuid4().hex}"
    workspace.mcp_token_hash = hash_api_token(token)
    p = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Contract")
    db.add(p)
    await db.flush()
    keys = ["A", "B", "C", "D", "E", "F", "G", "H"]
    reqs = {k: ProjectRequirement(project_id=p.id, key=k, title=f"Requirement {k}", description="d", category="general")
            for k in keys}
    reqs["H"].retired_at = datetime.now(UTC)
    db.add_all(reqs.values())
    await db.flush()
    tie = datetime.now(UTC) - timedelta(hours=1)
    v3 = "3.0.0-alpha.1"

    def ver(k, status, **kw):
        return RequirementVerification(requirement_id=reqs[k].id, status=status, confidence_band="low", score=50,
                                       method=kw.pop("method", "static_diff_v3"), **kw)
    db.add_all([
        # A: verified on code alone, security-critical: the engine asks for review
        ver("A", "verified", engine_version=v3, verdict_details_json={
            "status": "verified", "evidence_level": "static", "needs_human_review": True,
            "review_reasons": ["Security-critical: tests were not executed."]}),
        # B: partial from v2, flagged for review by v2
        ver("B", "partial", engine_version="2.0.0-alpha.1", method="static_diff_v2",
            verdict_details_json={"needs_human_review": True, "review_reasons": ["v2 review"]}),
        # C: v3 abstained (stored as inconclusive)
        ver("C", "inconclusive", engine_version=v3, verdict_details_json={"status": "blocked", "evidence_level": "none"}),
        # D: never checked; E: requirement changed in a newer baseline
        ver("E", "not_assessed"),
        # F: verified by an executed test, nothing to review
        ver("F", "verified", engine_version=v3, verdict_details_json={"status": "verified",
                                                                      "evidence_level": "executed_test"}),
        # G: engine and human verdict in the same instant: the human decision is the latest, counted once
        ver("G", "verified", engine_version=v3, verified_at=tie,
            verdict_details_json={"status": "verified", "evidence_level": "executed_test"}),
        ver("G", "partial", method="manual", verified_at=tie),
        # H: retired, never counted
        ver("H", "verified", engine_version=v3, verdict_details_json={"status": "verified", "evidence_level": "runtime"}),
    ])
    n = unique_int()
    user = User(github_id=n, github_login=f"ct-{n}", email=f"ct-{n}@example.com", role=UserRole.REVIEWER,
                workspace_id=workspace.id)
    db.add(user)
    await db.commit()
    return SimpleNamespace(project=p, reqs=reqs, token=token, user=user, repo=repo)


EXPECTED_REVIEW = {"A", "B", "C"}


async def test_every_surface_reports_the_same_coverage_and_review_needs(db, project):
    p, reqs, user = project.project, project.reqs, project.user
    hdr = {"Authorization": "Bearer " + create_access_token(user_id=user.id, workspace_id=user.workspace_id,
                                                           role=user.role.value, token_version=user.token_version)}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        detail = (await c.get(f"/assurance/projects/{p.id}", headers=hdr)).json()
        queue = (await c.get(f"/assurance/projects/{p.id}/review-queue", headers=hdr)).json()
        report = (await c.post(f"/assurance/projects/{p.id}/reports", headers=hdr)).json()
        snapshot = (await c.get(f"/reports/{report['id']}", headers=hdr)).json()["snapshot_json"]
    overview = await build_overview(db, project.repo.id)
    mcp_list = await list_requirements(project.token, project.repo.full_name, str(p.id))

    # 2 of 7 live requirements are verified (A, F); G's latest is the human `partial`; H is retired
    expected_pct = round(100 * 2 / 7, 1)
    api_cov = detail["coverage"]
    assert (api_cov["total"], api_cov["verified"], api_cov["partial"], api_cov["pending"]) == (7, 2, 2, 2)
    assert api_cov["coverage_pct"] == expected_pct and api_cov["contract_version"] == contract.CONTRACT_VERSION
    ov = next(x for x in overview.projects if x["name"] == "Contract")
    assert ov["coverage_pct"] == expected_pct and ov["requirements"]["total"] == 7
    assert ov["requirements"]["verified"] == 2 and ov["requirements"]["partial"] == 2    # G counted once
    assert mcp_list["coverage"]["coverage_pct"] == expected_pct
    assert snapshot["contract_version"] == contract.CONTRACT_VERSION
    es = next(v for v in snapshot.values() if isinstance(v, dict) and "coverage_pct" in v)
    assert es["coverage_pct"] == expected_pct and es["requirements"]["not_checked"] == 2
    assert f"2 of 7 requirements verified ({expected_pct}%" in es["text"]

    api_review = {r["key"] for r in detail["requirements"] if r["latest_verification"]
                  and r["latest_verification"]["needs_human_review"]}
    queue_review = {q["key"] for q in queue}
    mcp_review = {r["key"] for r in mcp_list["requirements"] if r["verdict"]["needs_human_review"]}
    report_review = {r["key"] for r in snapshot["requirements"] if r["needs_human_review"]}
    assert api_review == queue_review == mcp_review == report_review == EXPECTED_REVIEW

    single = await get_verification(project.token, project.repo.full_name, requirement_id=str(reqs["A"].id))
    assert single["status"] == "verified" and single["requires_human_approval"] is True
    assert single["verdict"]["verified_basis"] == "implementation" and single["verdict"]["enforcement"] == "advisory"
    gaps = await list_gaps(project.token, project.repo.full_name, str(p.id), include_static_findings=False)
    assert "A" in {g["key"] for g in gaps["gaps"]}        # verified, but the engine asked for a human
    statuses = {r["key"]: r["status"] for r in snapshot["requirements"]}
    assert statuses["C"] == "inconclusive" and statuses["D"] == statuses["E"] == "not_checked"
    assert statuses["G"] == "partial" and "H" not in statuses
