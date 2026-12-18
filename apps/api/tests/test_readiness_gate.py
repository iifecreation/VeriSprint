"""A16: a critical security failure blocks readiness whatever the coverage, and
approving a not-ready delivery needs an explicit, reasoned, audited override."""
from datetime import UTC, datetime

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.assurance_report import build_report_snapshot
from app.auth.security import create_access_token
from app.db.models import (
    AssuranceFinding, AssuranceProject, AuditLogEntry, ProjectRequirement, RequirementVerification, User, UserRole,
)
from app.main import app
from app.routers.assurance import _build_project_detail

from conftest import unique_int


def _bearer(u: User) -> dict[str, str]:
    return {"Authorization": "Bearer " + create_access_token(
        user_id=u.id, workspace_id=u.workspace_id, role=u.role.value, token_version=u.token_version)}


async def _fully_covered_project(db, workspace, repo, *, severity: str, category: str):
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name=f"Gate {severity}",
                               last_audited_at=datetime.now(UTC))
    db.add(project)
    await db.flush()
    for i in range(1, 6):
        r = ProjectRequirement(project_id=project.id, key=f"REQ-{i}", title=f"Feature {i}", description=f"Feature {i}")
        db.add(r)
        await db.flush()
        db.add(RequirementVerification(requirement_id=r.id, status="verified", confidence_band="high", score=95,
                                       rationale="tests and diff"))
    db.add(AssuranceFinding(project_id=project.id, repo_id=repo.id, severity=severity, category=category,
                            title="AWS secret key committed", description="Live key in config", file_path="app/settings.py"))
    reviewer = User(github_id=unique_int(), email=f"rv-{unique_int()}@example.com", role=UserRole.REVIEWER,
                    workspace_id=workspace.id)
    db.add(reviewer)
    await db.commit()
    return project, reviewer


async def test_critical_security_finding_blocks_readiness_at_full_coverage(db, workspace, repo):
    project, reviewer = await _fully_covered_project(db, workspace, repo, severity="critical", category="security_secret")

    detail = await _build_project_detail(db, project)
    assert detail.coverage.coverage_pct == 100.0 and detail.coverage.verified == 5
    assert detail.readiness_status == "not_ready"
    snapshot = await build_report_snapshot(db, project, detail)
    assert snapshot["executive_summary"]["readiness_status"] == "not_ready"
    assert snapshot["executive_summary"]["findings"]["critical"] == 1

    url = f"/assurance/projects/{project.id}/milestone-decision"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.post(url, json={"decision": "approved", "notes": "looks good"}, headers=_bearer(reviewer))
        assert r.status_code == 409 and "1 critical" in r.json()["detail"]
        r = await c.post(url, json={"decision": "approved", "notes": "ok", "override_blockers": True},
                         headers=_bearer(reviewer))
        assert r.status_code == 409  # a reason is required, not just the flag
        # Other decisions are never blocked.
        r = await c.post(url, json={"decision": "changes_requested", "notes": "rotate the key"}, headers=_bearer(reviewer))
        assert r.status_code == 200
        reason = "Key was revoked at the provider; client accepts the residual risk in writing."
        r = await c.post(url, json={"decision": "approved", "notes": reason, "override_blockers": True},
                         headers=_bearer(reviewer))
        assert r.status_code == 200
        assert r.json()["approval_status"] == "approved" and r.json()["readiness_status"] == "not_ready"

    rows = (await db.execute(select(AuditLogEntry).where(
        AuditLogEntry.entity_id == str(project.id), AuditLogEntry.action == "assurance.milestone_decision_recorded")
        .order_by(AuditLogEntry.created_at))).scalars().all()
    assert [(e.after_json["decision"], e.after_json["overrode_blockers"]) for e in rows] == [
        ("changes_requested", False), ("approved", True)]
    assert rows[-1].after_json["readiness_at_decision"] == "not_ready" and rows[-1].after_json["open_critical"] == 1
    assert rows[-1].after_json["notes"] == reason


async def test_single_high_finding_needs_review_and_approval_is_not_blocked(db, workspace, repo):
    project, reviewer = await _fully_covered_project(db, workspace, repo, severity="high", category="missing_tests")
    assert (await _build_project_detail(db, project)).readiness_status == "needs_review"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.post(f"/assurance/projects/{project.id}/milestone-decision",
                         json={"decision": "approved", "notes": ""}, headers=_bearer(reviewer))
    assert r.status_code == 200


async def test_report_never_presents_implementation_evidence_as_observed_behaviour(db, workspace, repo):
    """ADR-0008: a `verified` resting on code (or an unexecuted test) is labelled as implementation-only, a partial
    repository view is disclosed, and legacy verdicts are marked ungraded — in every rendering of the report."""
    from app.assurance_report import render_csv, render_markdown

    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Basis",
                               last_audited_at=datetime.now(UTC))
    db.add(project)
    await db.flush()

    def v3(level: str, complete: bool) -> dict:
        return {"status": "verified", "evidence_level": level, "criteria": [],
                "coverage": {"snapshot_complete": complete}}
    rows = [("REQ-1", "3.0.0-alpha.1", v3("runtime", True)), ("REQ-2", "3.0.0-alpha.1", v3("executed_test", True)),
            ("REQ-3", "3.0.0-alpha.1", v3("static", False)), ("REQ-4", None, None)]
    for key, engine, details in rows:
        r = ProjectRequirement(project_id=project.id, key=key, title=f"Feature {key}", description=f"Feature {key}")
        db.add(r)
        await db.flush()
        db.add(RequirementVerification(requirement_id=r.id, status="verified", confidence_band="high", score=100,
                                       rationale="x", engine_version=engine, verdict_details_json=details))
    await db.commit()

    snapshot = await build_report_snapshot(db, project, await _build_project_detail(db, project))
    labels = {q["key"]: q["status_label"] for q in snapshot["requirements"]}
    assert labels == {"REQ-1": "Verified (behaviour observed)", "REQ-2": "Verified (test executed)",
                      "REQ-3": "Verified (implementation only)", "REQ-4": "Verified (evidence not graded)"}
    assert snapshot["executive_summary"]["verified_basis"] == {"behaviour": 1, "tested": 1, "implementation": 1,
                                                               "ungraded": 1}
    gaps = " ".join(snapshot["unverified_areas"])
    assert "REQ-3 Feature REQ-3: verified as implementation found in the code; behaviour was not observed" in gaps
    assert "REQ-3 Feature REQ-3: only part of the repository was analysed" in gaps
    assert "REQ-4" in gaps and "REQ-1" not in gaps and "REQ-2" not in gaps

    md = render_markdown(snapshot, {"title": "t", "generated_at": "now", "version": 1, "input_hash": "0" * 64})
    assert "Verified (implementation only)" in md and "1 on implementation evidence only" in md
    assert "Repository only partly analysed" in md
    assert render_csv(snapshot).splitlines()[0].endswith(",evidence_basis")
