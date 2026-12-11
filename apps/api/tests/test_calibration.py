"""Calibration is workspace-level: monthly claim calibration for a repo with
no person in any row, field or filter (VeriSprint 2.0 rules out ranking)."""
from datetime import UTC, datetime

from httpx import ASGITransport, AsyncClient

from app.auth.security import create_access_token
from app.db.models import ConfidenceScore, ReconciliationFlag, ReconciliationFlagType, Ticket, User, UserRole
from app.main import app

from conftest import unique_int


def _bearer(u: User) -> dict[str, str]:
    return {"Authorization": "Bearer " + create_access_token(
        user_id=u.id, workspace_id=u.workspace_id, role=u.role.value, token_version=u.token_version)}


async def test_monthly_calibration_has_no_people_and_matches_overview_rules(db, workspace, other_workspace, repo):
    oct_, nov = datetime(2026, 10, 15, tzinfo=UTC), datetime(2026, 11, 15, tzinfo=UTC)
    a = Ticket(repo_id=repo.id, key="CAL-1", title="a", status="done", assignee_github_login="alice")
    b = Ticket(repo_id=repo.id, key="CAL-2", title="b", status="done", assignee_github_login="bob")
    c = Ticket(repo_id=repo.id, key="CAL-3", title="c", status="done")  # no assignee: still counted now
    d = Ticket(repo_id=repo.id, key="CAL-4", title="d", status="done")
    db.add_all([a, b, c, d])
    await db.flush()
    db.add_all([
        ConfidenceScore(ticket_id=a.id, score=40, rationale="x", computed_at=oct_),
        ConfidenceScore(ticket_id=a.id, score=90, rationale="x", computed_at=nov),  # latest wins: supported
        ConfidenceScore(ticket_id=b.id, score=72, rationale="x", computed_at=oct_),  # 72: below the 75 cut
        ConfidenceScore(ticket_id=c.id, score=95, rationale="x", computed_at=nov),
        ConfidenceScore(ticket_id=d.id, score=88, rationale="x", computed_at=nov),
        ReconciliationFlag(ticket_id=c.id, repo_id=repo.id, flag_type=ReconciliationFlagType.TICKET_DRIFT, question="q"),
        # A person-level flag must not affect calibration.
        ReconciliationFlag(ticket_id=d.id, repo_id=repo.id, person_github_login="dev",
                           flag_type=ReconciliationFlagType.ANOMALY_ACTIVITY_DROP, question="q"),
    ])
    member = User(github_id=unique_int(), github_login=f"cal-{unique_int()}", email=f"cal-{unique_int()}@example.com",
                  role=UserRole.VIEWER, workspace_id=workspace.id)
    outsider = User(github_id=unique_int(), github_login=f"cal-{unique_int()}", email=f"cal-{unique_int()}@example.com",
                    role=UserRole.WORKSPACE_ADMIN, workspace_id=other_workspace.id)
    db.add_all([member, outsider])
    await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get(f"/accuracy?repo_id={repo.id}", headers=_bearer(member))
        assert res.status_code == 200, res.text
        rows = res.json()
        # A person filter from the old API is not honoured: same answer.
        same = await client.get(f"/accuracy?repo_id={repo.id}&person=alice", headers=_bearer(member))
        assert same.json() == rows
        denied = await client.get(f"/accuracy?repo_id={repo.id}", headers=_bearer(outsider))
        assert denied.status_code in (403, 404)

    assert "alice" not in res.text and "bob" not in res.text
    assert all("person_github_login" not in r for r in rows)
    assert [r["month"] for r in rows] == ["2026-10", "2026-11"]
    october, november = rows
    # October: a (latest 90, supported) and b (72, not) → 1 of 2.
    assert october == {"month": "2026-10", "tickets_checked": 2, "tickets_supported": 1,
                       "tickets_with_open_flags": 0, "avg_confidence_score": 81.0, "supported_pct": 50.0}
    # November: a supported, c blocked by its drift flag, d supported (activity flag ignored) → 2 of 3.
    assert november["tickets_checked"] == 3 and november["tickets_supported"] == 2
    assert november["tickets_with_open_flags"] == 1 and november["supported_pct"] == 66.7


async def test_no_scores_means_no_rows(db, repo):
    from app.routers.accuracy import get_calibration

    assert await get_calibration(repo=repo, db=db) == []
