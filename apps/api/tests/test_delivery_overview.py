"""Phase 2: /dashboard becomes a delivery risk and verification overview built
only from stored verdicts, with nothing that measures individual people."""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.auth.security import create_access_token
from app.db.models import (
    AssuranceFinding,
    AssuranceProject,
    Commit,
    ConfidenceScore,
    ProjectRequirement,
    ReconciliationFlag,
    ReconciliationFlagType,
    RequirementVerification,
    Ticket,
    User,
    UserRole,
)
from app.delivery_overview import build_overview, claim_verdict
from app.main import app

from conftest import unique_int


def test_claim_verdicts_use_the_requirement_verifier_cuts():
    assert claim_verdict(None, False) == "not_scored"
    assert claim_verdict(75, False) == "supported"
    assert claim_verdict(90, True) == "partial"  # an open drift flag blocks "supported"
    assert claim_verdict(35, False) == "partial"
    assert claim_verdict(34, False) == "not_supported"


async def _seed(db, repo, workspace):
    now = datetime.now(UTC)
    t_ok = Ticket(repo_id=repo.id, key="OV-1", title="Login", status="done")
    t_bad = Ticket(repo_id=repo.id, key="OV-2", title="Billing", status="done")
    t_unscored = Ticket(repo_id=repo.id, key="OV-3", title="Export", status="in_review")
    t_flagged = Ticket(repo_id=repo.id, key="OV-4", title="Search", status="done")
    t_open = Ticket(repo_id=repo.id, key="OV-5", title="Later", status="todo")  # not a claim
    db.add_all([t_ok, t_bad, t_unscored, t_flagged, t_open])
    await db.flush()
    db.add_all([
        # Only the latest score counts: OV-1 went from 20 to 88.
        ConfidenceScore(ticket_id=t_ok.id, score=20, rationale="old", computed_at=now - timedelta(days=2)),
        ConfidenceScore(ticket_id=t_ok.id, score=88, rationale="new", computed_at=now - timedelta(hours=1)),
        ConfidenceScore(ticket_id=t_bad.id, score=12, rationale="thin"),
        ConfidenceScore(ticket_id=t_flagged.id, score=91, rationale="ok"),
        ReconciliationFlag(ticket_id=t_flagged.id, repo_id=repo.id, flag_type=ReconciliationFlagType.TICKET_DRIFT,
                           question="OV-4 scope grew"),
        # A person-level signal must never surface here.
        ReconciliationFlag(repo_id=repo.id, person_github_login="dev1",
                           flag_type=ReconciliationFlagType.ANOMALY_ACTIVITY_DROP, question="dev1 activity dropped"),
        Commit(repo_id=repo.id, sha=f"{unique_int():040d}", author_github_login="a", message="tidy",
               committed_at=now - timedelta(days=1), raw_diff_object_key="k"),
        Commit(repo_id=repo.id, sha=f"{unique_int():040d}", author_github_login="a", message="ancient",
               committed_at=now - timedelta(days=90), raw_diff_object_key="k"),
    ])
    proj = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Checkout",
                            last_audited_at=now - timedelta(hours=3))
    never = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Admin")
    db.add_all([proj, never])
    await db.flush()
    r1 = ProjectRequirement(project_id=proj.id, key="R1", title="Pay")
    r2 = ProjectRequirement(project_id=proj.id, key="R2", title="Refund")
    r3 = ProjectRequirement(project_id=proj.id, key="R3", title="Receipt")
    db.add_all([r1, r2, r3])
    await db.flush()
    db.add_all([
        RequirementVerification(requirement_id=r1.id, status="missing", verified_at=now - timedelta(days=1)),
        RequirementVerification(requirement_id=r1.id, status="verified", verified_at=now),
        RequirementVerification(requirement_id=r2.id, status="missing", verified_at=now),
        AssuranceFinding(project_id=proj.id, repo_id=repo.id, severity="critical", category="security_secret",
                         title="Key in repo", description="d"),
    ])
    await db.commit()
    return proj, never


async def test_overview_counts_only_what_the_evidence_says(db, workspace, repo):
    proj, never = await _seed(db, repo, workspace)
    o = await build_overview(db, repo.id)

    assert o.claims == {"claimed": 4, "supported": 1, "partial": 1, "not_supported": 1, "not_scored": 1}
    assert o.requirements == {"total": 3, "verified": 1, "partial": 0, "contradicted": 0, "missing": 1, "inconclusive": 0,
                             "unverifiable": 0, "pending": 1}
    by_name = {p["name"]: p for p in o.projects}
    assert by_name["Checkout"]["readiness_status"] == "not_ready"
    assert by_name["Checkout"]["coverage_pct"] == 33.3
    assert by_name["Admin"]["readiness_status"] == "not_audited"
    assert by_name["Admin"]["coverage_pct"] is None  # no requirements: unknown, not 0%
    assert o.orphan_commits_30d == 1  # the 90-day-old commit is outside the window
    assert o.open_flags == 1  # the activity-drop flag is excluded

    titles = [r.title for r in o.risks]
    assert o.risks[0].severity == "critical" and "Checkout" in o.risks[0].title
    assert "OV-2 is marked done" in titles and "OV-3 is marked in review" in titles
    assert not any("OV-1" in t for t in titles)
    assert all("dev1" not in r.detail for r in o.risks)
    assert o.freshness["last_audit_at"] is not None and o.freshness["last_requirement_check_at"] is not None


async def test_overview_endpoint_is_tenant_scoped(db, workspace, other_workspace, repo):
    await _seed(db, repo, workspace)
    outsider = User(github_id=unique_int(), github_login=f"ov-{unique_int()}", email=f"ov-{unique_int()}@example.com",
                    role=UserRole.WORKSPACE_ADMIN, workspace_id=other_workspace.id)
    member = User(github_id=unique_int(), github_login=f"ov-{unique_int()}", email=f"ov-{unique_int()}@example.com",
                  role=UserRole.VIEWER, workspace_id=workspace.id)
    db.add_all([outsider, member])
    await db.commit()

    def bearer(u: User) -> dict[str, str]:
        return {"Authorization": "Bearer " + create_access_token(
            user_id=u.id, workspace_id=u.workspace_id, role=u.role.value, token_version=u.token_version)}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        ok = await client.get(f"/dashboard/overview?repo_id={repo.id}", headers=bearer(member))
        assert ok.status_code == 200, ok.text
        body = ok.json()
        assert body["claims"]["claimed"] == 4 and body["risk_total"] >= 5
        denied = await client.get(f"/dashboard/overview?repo_id={repo.id}", headers=bearer(outsider))
        assert denied.status_code in (403, 404)


async def test_empty_repo_reports_unknowns_not_zeros(db, repo):
    o = await build_overview(db, repo.id)
    assert o.claims["claimed"] == 0 and o.risks == [] and o.projects == []
    assert all(v is None for v in o.freshness.values())
