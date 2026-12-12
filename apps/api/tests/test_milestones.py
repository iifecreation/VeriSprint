"""Phase 4 milestones over HTTP: immutable submissions, checks frozen as report
versions, reviewer decisions with reasons and separation of duties, disputes
and rechecks that keep history (A15), client access scoped to active grants
with revoke/expiry denying everything including PDFs (A14), and role and
tenant isolation."""
import secrets
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.auth.security import create_access_token
from app.db.models import AssuranceFinding, AssuranceProject, Commit, ProjectRequirement, User, UserRole
from app.main import app

from conftest import unique_int
from test_assurance_reports import _pdf_text


def _bearer(u: User) -> dict[str, str]:
    return {"Authorization": "Bearer " + create_access_token(
        user_id=u.id, workspace_id=u.workspace_id, role=u.role.value, token_version=u.token_version)}


def _user(ws, role) -> User:
    n = unique_int()
    return User(github_id=n, github_login=f"ms-{n}", email=f"ms-{n}@example.com", role=role, workspace_id=ws.id)


@pytest.fixture
async def setup(db, workspace, other_workspace, repo):
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Checkout M3",
                               last_audited_at=datetime.now(UTC) - timedelta(minutes=5))
    db.add(project)
    await db.flush()
    db.add(ProjectRequirement(project_id=project.id, key="REQ-1", title="Card payments", description="Pay by card"))
    sha = secrets.token_hex(20)
    db.add(Commit(repo_id=repo.id, sha=sha, author_github_login="dev", message="card payments",
                  committed_at=datetime.now(UTC) - timedelta(hours=1), raw_diff_object_key="k"))
    db.add(Commit(repo_id=repo.id, sha=secrets.token_hex(20), author_github_login="dev", message="tidy",
                  committed_at=datetime.now(UTC) - timedelta(hours=2), raw_diff_object_key="k"))
    users = {
        "admin": _user(workspace, UserRole.WORKSPACE_ADMIN), "manager": _user(workspace, UserRole.MANAGER),
        "reviewer": _user(workspace, UserRole.REVIEWER), "reviewer2": _user(workspace, UserRole.REVIEWER),
        "developer": _user(workspace, UserRole.DEVELOPER), "viewer": _user(workspace, UserRole.VIEWER),
        "client": _user(workspace, UserRole.CLIENT), "client2": _user(workspace, UserRole.CLIENT),
        "outsider": _user(other_workspace, UserRole.WORKSPACE_ADMIN),
        "outsider_client": _user(other_workspace, UserRole.CLIENT),
    }
    db.add_all(users.values())
    await db.commit()
    return project, users, sha


async def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _create(c, project, u) -> dict:
    r = await c.post(f"/assurance/projects/{project.id}/milestones", headers=_bearer(u),
                     json={"name": "Milestone 3: payments", "due_date": "2027-01-15", "contract_ref": "SOW-12 §3"})
    assert r.status_code == 201, r.text
    return r.json()


async def test_submit_check_decide_with_reasons_and_separation_of_duties(db, setup, repo):
    project, u, sha = setup
    async with await _client() as c:
        assert (await c.post(f"/assurance/projects/{project.id}/milestones", headers=_bearer(u["developer"]),
                             json={"name": "x" * 5})).status_code == 403
        assert (await c.post(f"/assurance/projects/{project.id}/milestones", headers=_bearer(u["viewer"]),
                             json={"name": "x" * 5})).status_code == 403
        m = await _create(c, project, u["manager"])
        mid = m["id"]
        assert m["status"] == "open" and m["contract_ref"] == "SOW-12 §3" and m["events"][0]["kind"] == "created"

        sub = f"/milestones/{mid}/submissions"
        assert (await c.post(sub, headers=_bearer(u["developer"]), json={"delivery_ref": "main-branch"})).status_code == 422
        assert (await c.post(sub, headers=_bearer(u["developer"]), json={"delivery_ref": "f" * 40})).status_code == 422
        assert (await c.post(sub, headers=_bearer(u["viewer"]), json={"delivery_ref": sha[:10]})).status_code == 403
        assert (await c.post(sub, headers=_bearer(u["client"]), json={"delivery_ref": sha[:10]})).status_code == 403
        r = await c.post(sub, headers=_bearer(u["developer"]), json={"delivery_ref": sha[:10].upper(), "notes": "Ready"})
        assert r.status_code == 201, r.text
        d = r.json()
        assert d["status"] == "submitted"
        s1 = d["submissions"][0]
        assert s1["delivery_ref"] == sha and s1["version"] == 1  # stored as the full, immutable SHA
        assert len(s1["checks"]) == 1 and s1["checks"][0]["attempt"] == 1 and len(s1["checks"][0]["input_hash"]) == 64
        assert (await c.post(sub, headers=_bearer(u["developer"]), json={"delivery_ref": sha})).status_code == 409

        dec = f"/milestones/{mid}/decisions"
        body = {"decision": "changes_requested", "reason": "Refund flow is missing from the delivery."}
        assert (await c.post(dec, headers=_bearer(u["developer"]), json=body)).status_code == 403
        assert (await c.post(dec, headers=_bearer(u["manager"]), json=body)).status_code == 403
        assert (await c.post(dec, headers=_bearer(u["reviewer"]), json={**body, "reason": "no"})).status_code == 422
        r = await c.post(dec, headers=_bearer(u["reviewer"]), json=body)
        assert r.status_code == 201 and r.json()["status"] == "changes_requested"

        # The reviewer resubmits themself: they may not decide on their own delivery.
        r = await c.post(sub, headers=_bearer(u["reviewer"]), json={"delivery_ref": sha})
        assert r.status_code == 201 and r.json()["submissions"][0]["version"] == 2
        accept = {"decision": "accepted", "reason": "All agreed requirements are delivered."}
        r = await c.post(dec, headers=_bearer(u["reviewer"]), json=accept)
        assert r.status_code == 403 and "someone else" in r.json()["detail"]

        # A critical finding makes the latest check Not Ready after a recheck.
        db.add(AssuranceFinding(project_id=project.id, repo_id=repo.id, severity="critical", category="security_secret",
                                title="Live key committed", description="A live key is in config."))
        await db.commit()
        r = await c.post(f"/milestones/{mid}/recheck", headers=_bearer(u["reviewer2"]),
                         json={"reason": "New critical finding reported."})
        assert r.status_code == 201
        assert r.json()["submissions"][0]["checks"][0]["readiness"] == "not_ready"
        r = await c.post(dec, headers=_bearer(u["reviewer2"]), json=accept)
        assert r.status_code == 409 and "Not Ready" in r.json()["detail"]
        r = await c.post(dec, headers=_bearer(u["reviewer2"]),
                         json={**accept, "override_blockers": True, "reason": "Client accepts the key rotation risk in writing."})
        assert r.status_code == 201 and r.json()["status"] == "accepted"
        assert (await c.post(sub, headers=_bearer(u["developer"]), json={"delivery_ref": sha})).status_code == 409

        final = (await c.get(f"/milestones/{mid}", headers=_bearer(u["viewer"]))).json()
        kinds = [e["kind"] for e in final["events"]]
        assert kinds == ["created", "submitted", "checked", "decision", "submitted", "checked", "checked", "decision"]
        decisions = [e for e in final["events"] if e["kind"] == "decision"]
        assert decisions[0]["body"] == body["reason"] and decisions[0]["actor_role"] == "reviewer"
        assert "despite Not Ready" in decisions[1]["body"]

        export = (await c.get(f"/milestones/{mid}/export", headers=_bearer(u["manager"]))).json()
        assert "does not approve payment" in export["notice"] and export["milestone"]["status"] == "accepted"
    audits = (await db.execute(text("SELECT action FROM audit_log_entries WHERE entity_id = :m ORDER BY created_at"),
                               {"m": mid})).scalars().all()
    assert "milestone.decision_recorded" in audits and "milestone.rechecked" in audits


async def test_accepting_an_unaudited_delivery_needs_an_override(db, setup):
    project, u, sha = setup
    project.last_audited_at = None
    await db.commit()
    async with await _client() as c:
        mid = (await _create(c, project, u["admin"]))["id"]
        d = (await c.post(f"/milestones/{mid}/submissions", headers=_bearer(u["developer"]), json={"delivery_ref": sha})).json()
        assert d["submissions"][0]["checks"][0]["readiness"] == "not_audited"
        r = await c.post(f"/milestones/{mid}/decisions", headers=_bearer(u["reviewer"]),
                         json={"decision": "accepted", "reason": "Looks done to me, ship it."})
        assert r.status_code == 409 and "Not Audited" in r.json()["detail"]


async def test_dispute_then_recheck_keeps_history(db, setup):
    """A15: a contractor disputes a verdict; a reviewer runs the recheck; the
    first check and its report version are unchanged."""
    project, u, sha = setup
    async with await _client() as c:
        mid = (await _create(c, project, u["admin"]))["id"]
        await c.post(f"/milestones/{mid}/submissions", headers=_bearer(u["developer"]), json={"delivery_ref": sha})
        r = await c.post(f"/milestones/{mid}/decisions", headers=_bearer(u["reviewer"]),
                         json={"decision": "rejected", "reason": "Card payments are not in the delivery."})
        first = r.json()["submissions"][0]["checks"][0]

        r = await c.post(f"/milestones/{mid}/disputes", headers=_bearer(u["developer"]),
                         json={"reason": "Card payments landed in this commit; please recheck.", "request_recheck": True})
        assert r.status_code == 201
        d = r.json()
        assert d["status"] == "disputed" and d["open_recheck_request"] is True
        assert (await c.post(f"/milestones/{mid}/recheck", headers=_bearer(u["developer"]),
                             json={"reason": "I want a recheck now."})).status_code == 403

        r = await c.post(f"/milestones/{mid}/recheck", headers=_bearer(u["reviewer"]),
                         json={"reason": "Contractor disputes the rejection."})
        assert r.status_code == 201
        d = r.json()
        assert d["status"] == "submitted" and d["open_recheck_request"] is False
        checks = d["submissions"][0]["checks"]
        assert [ch["attempt"] for ch in checks] == [2, 1]
        assert checks[1] == first  # the original check is untouched
        assert checks[0]["report_id"] != first["report_id"] and checks[0]["reason"] == "Contractor disputes the rejection."
        kinds = [e["kind"] for e in d["events"]]
        assert kinds[-4:] == ["decision", "dispute", "recheck_requested", "checked"]

    # History is append-only in the database itself.
    for stmt in ("UPDATE milestone_events SET body = 'edited' WHERE milestone_id = :m",
                 "DELETE FROM milestone_events WHERE milestone_id = :m"):
        with pytest.raises(DBAPIError, match="append-only"):
            await db.execute(text(stmt), {"m": mid})
        await db.rollback()


async def test_client_sees_only_granted_milestones_and_loses_everything_on_revoke_or_expiry(db, setup):
    """A14: revoked or expired access is denied everywhere, including the PDF."""
    project, u, sha = setup
    async with await _client() as c:
        mid = (await _create(c, project, u["admin"]))["id"]
        other_mid = (await _create(c, project, u["admin"]))["id"]
        d = (await c.post(f"/milestones/{mid}/submissions", headers=_bearer(u["developer"]), json={"delivery_ref": sha})).json()
        check_id = d["submissions"][0]["checks"][0]["id"]
        base = f"/client/milestones/{mid}"
        cl = _bearer(u["client"])

        assert (await c.get(base, headers=cl)).status_code == 404  # no grant yet
        assert (await c.get(f"/milestones/{mid}", headers=cl)).status_code == 403  # internal API is closed to clients
        assert (await c.get("/client/milestones", headers=_bearer(u["developer"]))).status_code == 403
        assert (await c.post(f"/milestones/{mid}/clients", headers=_bearer(u["developer"]),
                             json={"email": u["client"].email})).status_code == 403
        assert (await c.post(f"/milestones/{mid}/clients", headers=_bearer(u["admin"]),
                             json={"email": u["developer"].email})).status_code == 422
        assert (await c.post(f"/milestones/{mid}/clients", headers=_bearer(u["admin"]),
                             json={"email": u["outsider_client"].email})).status_code == 422  # other tenant's client
        r = await c.post(f"/milestones/{mid}/clients", headers=_bearer(u["admin"]), json={"email": u["client"].email.upper()})
        assert r.status_code == 201
        grant_id = r.json()["client_access"][0]["id"]

        listed = (await c.get("/client/milestones", headers=cl)).json()
        assert [m["id"] for m in listed] == [mid]  # not other_mid
        assert (await c.get(f"/client/milestones/{other_mid}", headers=cl)).status_code == 404
        assert (await c.get(base, headers=_bearer(u["client2"]))).status_code == 404  # grants are per person
        detail = (await c.get(base, headers=cl)).json()
        assert detail["client_access"] == [] and not any(e["kind"].startswith("client_access") for e in detail["events"])
        pdf = await c.get(f"{base}/checks/{check_id}/pdf", headers=cl)
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
        assert "Shared summary" in _pdf_text(pdf.content)
        assert (await c.post(f"{base}/comments", headers=cl, json={"body": "When will refunds land?"})).status_code == 201
        r = await c.post(f"{base}/disputes", headers=cl, json={"reason": "Card payments fail on our staging site."})
        assert r.status_code == 201 and r.json()["status"] == "disputed"
        assert (await c.post(f"/milestones/{mid}/decisions", headers=cl,
                             json={"decision": "accepted", "reason": "Looks fine to me."})).status_code == 403

        r = await c.delete(f"/milestones/{mid}/clients/{grant_id}", headers=_bearer(u["admin"]))
        assert r.status_code == 200 and r.json()["client_access"][0]["active"] is False
        assert (await c.get("/client/milestones", headers=cl)).json() == []
        for resp in (await c.get(base, headers=cl), await c.get(f"{base}/checks/{check_id}/pdf", headers=cl),
                     await c.post(f"{base}/comments", headers=cl, json={"body": "still here?"})):
            assert resp.status_code == 404

        r = await c.post(f"/milestones/{mid}/clients", headers=_bearer(u["admin"]),
                         json={"email": u["client"].email, "expires_in_days": 7})
        assert (await c.get(f"{base}/checks/{check_id}/pdf", headers=cl)).status_code == 200
        await db.execute(text("UPDATE milestone_client_access SET expires_at = now() - interval '1 minute' "
                              "WHERE milestone_id = :m AND revoked_at IS NULL"), {"m": mid})
        await db.commit()
        assert (await c.get(base, headers=cl)).status_code == 404
        assert (await c.get(f"{base}/checks/{check_id}/pdf", headers=cl)).status_code == 404


async def test_other_workspace_cannot_reach_milestones(db, setup):
    project, u, sha = setup
    async with await _client() as c:
        mid = (await _create(c, project, u["admin"]))["id"]
        out = _bearer(u["outsider"])
        assert (await c.get(f"/milestones/{mid}", headers=out)).status_code == 404
        assert (await c.get(f"/assurance/projects/{project.id}/milestones", headers=out)).status_code in (403, 404)
        assert (await c.post(f"/assurance/projects/{project.id}/milestones", headers=out,
                             json={"name": "Hijack"})).status_code in (403, 404)
        for path, body in ((f"/milestones/{mid}/submissions", {"delivery_ref": sha}),
                           (f"/milestones/{mid}/decisions", {"decision": "accepted", "reason": "cross tenant accept"}),
                           (f"/milestones/{mid}/disputes", {"reason": "cross tenant dispute"}),
                           (f"/milestones/{mid}/recheck", {"reason": "cross tenant recheck"}),
                           (f"/milestones/{mid}/clients", {"email": u["outsider_client"].email})):
            assert (await c.post(path, headers=out, json=body)).status_code == 404, path
        assert (await c.get(f"/client/milestones/{mid}", headers=_bearer(u["outsider_client"]))).status_code == 404
        detail = (await c.get(f"/milestones/{mid}", headers=_bearer(u["viewer"]))).json()
        assert detail["status"] == "open" and [e["kind"] for e in detail["events"]] == ["created"]


async def test_cors_exposes_download_filename():
    async with await _client() as c:
        r = await c.get("/health", headers={"Origin": "http://localhost:53000"})
    assert "content-disposition" in r.headers.get("access-control-expose-headers", "").lower()
