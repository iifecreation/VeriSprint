"""Human review engine: roles, tenant isolation, reasons, override limits, append-only history, queue."""
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.auth.security import create_access_token
from app.db.models import AssuranceProject, ProjectRequirement, RequirementVerification, User, UserRole
from app.main import app

from conftest import unique_int


def _bearer(u: User) -> dict[str, str]:
    return {"Authorization": "Bearer " + create_access_token(
        user_id=u.id, workspace_id=u.workspace_id, role=u.role.value, token_version=u.token_version)}


def _user(ws, role) -> User:
    n = unique_int()
    return User(github_id=n, github_login=f"vr-{n}", email=f"vr-{n}@example.com", role=role, workspace_id=ws.id)


@pytest.fixture
async def setup(db, workspace, other_workspace, repo):
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Review project")
    db.add(project)
    await db.flush()
    reqs = {k: ProjectRequirement(project_id=project.id, key=k, title=f"Requirement {k}", description="d") for k in ("A", "B", "C")}
    db.add_all(reqs.values())
    await db.flush()
    vers = {
        "A": RequirementVerification(requirement_id=reqs["A"].id, status="partial", method="static_diff_v2", engine_version="2.0.0-alpha.1",
                                     verdict_details_json={"needs_human_review": True, "security_critical": True,
                                                           "review_reasons": ["No passing runtime verification."],
                                                           "rule_trace": ["R8a:major_defects:todo"]}),
        "B": RequirementVerification(requirement_id=reqs["B"].id, status="contradicted", method="static_diff_v2", engine_version="2.0.0-alpha.1",
                                     verdict_details_json={"needs_human_review": True, "review_reasons": ["Blocking contradiction(s): stub."],
                                                           "rule_trace": ["R4:blocking_contradiction:stub"]}),
        "C": RequirementVerification(requirement_id=reqs["C"].id, status="verified", method="static_diff_v2", engine_version="2.0.0-alpha.1",
                                     verdict_details_json={"needs_human_review": False, "rule_trace": ["R9:all_criteria_grounded_and_tested"]}),
    }
    db.add_all(vers.values())
    users = {r: _user(workspace, role) for r, role in [
        ("reviewer", UserRole.REVIEWER), ("admin", UserRole.WORKSPACE_ADMIN), ("developer", UserRole.DEVELOPER),
        ("viewer", UserRole.VIEWER), ("client", UserRole.CLIENT)]}
    users["outsider"] = _user(other_workspace, UserRole.REVIEWER)
    db.add_all(users.values())
    await db.commit()
    return project, reqs, vers, users


async def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_only_reviewers_can_decide_and_tenants_are_isolated(db, setup):
    project, reqs, vers, u = setup
    url = f"/assurance/verifications/{vers['A'].id}/reviews"
    body = {"decision": "confirm", "reason": "Reviewed the diff and agree with the verdict."}
    async with await _client() as c:
        for role in ("developer", "viewer", "client"):
            assert (await c.post(url, headers=_bearer(u[role]), json=body)).status_code == 403, role
        assert (await c.post(url, json=body)).status_code in (401, 403)
        assert (await c.post(url, headers=_bearer(u["outsider"]), json=body)).status_code in (403, 404)
        assert (await c.get(f"/assurance/projects/{project.id}/review-queue", headers=_bearer(u["outsider"]))).status_code in (403, 404)
        assert (await c.get(f"/assurance/requirements/{reqs['A'].id}/reviews", headers=_bearer(u["outsider"]))).status_code in (403, 404)
        r = await c.post(url, headers=_bearer(u["reviewer"]), json=body)
        assert r.status_code == 201 and r.json()["decision"] == "confirm" and r.json()["original_status"] == "partial"
        assert (await c.post(f"/assurance/verifications/{vers['A'].id}/reviews", headers=_bearer(u["admin"]), json=body)).status_code == 201


async def test_reason_is_required_and_override_rules(db, setup):
    project, reqs, vers, u = setup
    hdr = _bearer(u["reviewer"])
    async with await _client() as c:
        url_a = f"/assurance/verifications/{vers['A'].id}/reviews"
        assert (await c.post(url_a, headers=hdr, json={"decision": "confirm", "reason": "ok"})).status_code == 422
        assert (await c.post(url_a, headers=hdr, json={"decision": "approve", "reason": "x" * 20})).status_code == 422
        assert (await c.post(url_a, headers=hdr, json={"decision": "override", "reason": "x" * 20})).status_code == 422  # no final_status
        assert (await c.post(url_a, headers=hdr, json={"decision": "override", "reason": "x" * 20, "final_status": "partial"})).status_code == 422
        assert (await c.post(url_a, headers=hdr, json={"decision": "confirm", "reason": "x" * 20, "final_status": "verified"})).status_code == 422
        # contradicted (blocking) can never be overridden to verified
        url_b = f"/assurance/verifications/{vers['B'].id}/reviews"
        r = await c.post(url_b, headers=hdr, json={"decision": "override", "reason": "I think it is fine really.", "final_status": "verified"})
        assert r.status_code == 422 and "recheck" in r.json()["detail"]
        # partial -> verified is allowed for a human with a reason, and writes a manual verification
        r = await c.post(url_a, headers=hdr, json={"decision": "override", "reason": "Runtime evidence reviewed offline in the staging run.",
                                                   "final_status": "verified"})
        assert r.status_code == 201 and r.json()["final_status"] == "verified"
    rows = (await db.execute(text("select status, method, engine_version from requirement_verifications "
                                  "where requirement_id=:r order by verified_at, id"), {"r": reqs["A"].id})).all()
    assert [x[0] for x in rows] == ["partial", "verified"] and rows[-1][1] == "manual"
    audit = (await db.execute(text("select count(*) from audit_log_entries where action='assurance.verdict_override'"))).scalar()
    assert audit >= 1


async def test_stale_verdict_is_rejected_and_history_is_append_only(db, setup):
    project, reqs, vers, u = setup
    hdr = _bearer(u["reviewer"])
    async with await _client() as c:
        url = f"/assurance/verifications/{vers['A'].id}/reviews"
        assert (await c.post(url, headers=hdr, json={"decision": "request_recheck", "reason": "Please rerun after the fix lands."})).status_code == 201
        db.add(RequirementVerification(requirement_id=reqs["A"].id, status="verified", method="static_diff_v2"))
        await db.commit()
        assert (await c.post(url, headers=hdr, json={"decision": "confirm", "reason": "Confirming an out-of-date result."})).status_code == 409
        hist = (await c.get(f"/assurance/requirements/{reqs['A'].id}/reviews", headers=hdr)).json()
        assert [h["decision"] for h in hist] == ["request_recheck"]
    with pytest.raises(DBAPIError):
        await db.execute(text("update verdict_reviews set reason='rewritten history'"))
    await db.rollback()


async def test_review_queue_lists_only_flagged_unreviewed_verdicts(db, setup):
    project, reqs, vers, u = setup
    hdr = _bearer(u["viewer"])  # read access for every internal role
    async with await _client() as c:
        q = (await c.get(f"/assurance/projects/{project.id}/review-queue", headers=hdr)).json()
        assert {i["key"] for i in q} == {"A", "B"}
        a = next(i for i in q if i["key"] == "A")
        assert a["security_critical"] and a["review_reasons"]
        assert (await c.post(f"/assurance/verifications/{vers['B'].id}/reviews", headers=_bearer(u["reviewer"]),
                             json={"decision": "confirm", "reason": "Agree: the handler is a stub."})).status_code == 201
        q2 = (await c.get(f"/assurance/projects/{project.id}/review-queue", headers=hdr)).json()
        assert {i["key"] for i in q2} == {"A"}
