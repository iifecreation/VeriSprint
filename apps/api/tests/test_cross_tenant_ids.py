"""A09: knowing another workspace's report, evidence, requirement or project ID
gives no access. Every ID-addressed route answers 403/404 to an outsider, leaks
nothing from the record, and changes nothing."""
from datetime import UTC, datetime

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.auth.security import create_access_token
from app.db.models import (
    AssuranceProject, ClientPortalLink, Commit, ProjectRequirement, Ticket, User, UserRole,
)
from app.main import app

from conftest import unique_int

SENTINEL = "zebra-sentinel-7c1f"


def _bearer(u: User) -> dict[str, str]:
    return {"Authorization": "Bearer " + create_access_token(
        user_id=u.id, workspace_id=u.workspace_id, role=u.role.value, token_version=u.token_version)}


async def test_outsider_cannot_reach_another_workspaces_records_by_id(db, workspace, other_workspace, repo):
    owner = User(github_id=unique_int(), email=f"own-{unique_int()}@example.com", role=UserRole.OWNER, workspace_id=workspace.id)
    outsider = User(github_id=unique_int(), email=f"out-{unique_int()}@example.com", role=UserRole.OWNER,
                    workspace_id=other_workspace.id)
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name=f"Project {SENTINEL}",
                               spec_markdown=f"- Secret plan {SENTINEL}")
    db.add_all([owner, outsider, project])
    await db.flush()
    req = ProjectRequirement(project_id=project.id, key="REQ-1", title=f"Req {SENTINEL}", description=SENTINEL)
    commit = Commit(repo_id=repo.id, sha="d" * 40, author_github_login="dev", message=f"commit {SENTINEL}",
                    committed_at=datetime.now(UTC), raw_diff_object_key="k_xt", touched_file_paths=["a.py"])
    ticket = Ticket(repo_id=repo.id, key="XT-1", title=f"Ticket {SENTINEL}", status="in_progress")
    db.add_all([req, commit, ticket])
    await db.commit()
    ids = {"p": project.id, "r": req.id, "c": commit.id, "t": ticket.id, "repo": repo.id}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        h = _bearer(owner)
        baseline = (await c.post(f"/assurance/projects/{ids['p']}/baselines", headers=h,
                                 json={"source_text": f"- Feature {SENTINEL}\n  - It works"})).json()
        report = (await c.post(f"/assurance/projects/{ids['p']}/reports", headers=h)).json()
        share = (await c.post(f"/reports/{report['id']}/shares", headers=h, json={"expires_in_days": 7})).json()
        assert {"id"} <= set(baseline) and {"id"} <= set(report) and {"id"} <= set(share)
        p, b, rep = ids["p"], baseline["id"], report["id"]
        calls = [
            ("GET", f"/assurance/projects/{p}", None),
            ("GET", f"/assurance/projects/{p}/baselines", None),
            ("POST", f"/assurance/projects/{p}/baselines", {"source_text": "- Take over"}),
            ("GET", f"/assurance/baselines/{b}", None),
            ("PATCH", f"/assurance/baselines/{b}/requirements/REQ-1", {"lock_version": 1, "title": "Hijacked"}),
            ("DELETE", f"/assurance/baselines/{b}/requirements/REQ-1?lock_version=1", None),
            ("POST", f"/assurance/baselines/{b}/confirm", {"lock_version": 1, "accept_as_written": []}),
            ("POST", f"/assurance/projects/{p}/extract", {"spec_markdown": "- Take over"}),
            ("POST", f"/assurance/projects/{p}/requirements", {"title": "Injected requirement"}),
            ("PATCH", f"/assurance/requirements/{ids['r']}", {"title": "Hijacked"}),
            ("DELETE", f"/assurance/requirements/{ids['r']}", None),
            ("POST", f"/assurance/projects/{p}/verify", None),
            ("POST", f"/assurance/projects/{p}/audit", None),
            ("POST", f"/assurance/projects/{p}/runtime-audit", {"confirm_non_production": True, "staging_url": "https://x.test"}),
            ("POST", f"/assurance/projects/{p}/import-tickets", {}),
            ("POST", f"/assurance/projects/{p}/milestone-decision", {"decision": "approved", "notes": "x" * 30, "override_blockers": True}),
            ("GET", f"/assurance/projects/{p}/regressions", None),
            ("GET", f"/assurance/projects/{p}/runs", None),
            ("GET", f"/assurance/projects/{p}/reports", None),
            ("POST", f"/assurance/projects/{p}/reports", None),
            ("POST", f"/assurance/projects/{p}/report", {"expires_in_days": 7}),
            ("GET", f"/reports/{rep}", None),
            ("GET", f"/reports/{rep}/export?format=json", None),
            ("GET", f"/reports/{rep}/export?format=pdf", None),
            ("GET", f"/reports/{rep}/shares", None),
            ("POST", f"/reports/{rep}/shares", {"expires_in_days": 7}),
            ("DELETE", f"/reports/{rep}/shares/{share['id']}", None),
            ("POST", f"/orphan-commits/{ids['c']}/link", {"ticket_key": "XT-1"}),
            ("GET", f"/repos/{ids['repo']}/orphan-commits", None),
            ("GET", f"/repos/{ids['repo']}", None),
            ("GET", f"/tickets/{ids['t']}", None),
            ("PATCH", f"/tickets/{ids['t']}", {"title": "Hijacked"}),
            ("GET", f"/tickets/{ids['t']}/impact-map", None),
        ]
        ho = _bearer(outsider)
        assert (await c.get("/repos", headers=ho)).status_code == 200  # the outsider's token itself works
        leaks = []
        for method, url, body in calls:
            r = await c.request(method, url, headers=ho, json=body)
            if r.status_code not in (403, 404) or SENTINEL in r.text:
                leaks.append((method, url, r.status_code, r.text[:120]))
        assert leaks == []

        # The owner still sees everything unchanged.
        detail = (await c.get(f"/assurance/projects/{p}", headers=h)).json()
        assert detail["name"] == f"Project {SENTINEL}" and detail["approval_status"] != "approved"
        assert (await c.get(f"/assurance/baselines/{b}", headers=h)).json()["lock_version"] == baseline["lock_version"]
        assert len((await c.get(f"/assurance/projects/{p}/reports", headers=h)).json()) == 1

    db.expire_all()
    assert (await db.get(ProjectRequirement, ids["r"])).title == f"Req {SENTINEL}"
    assert (await db.get(Ticket, ids["t"])).title == f"Ticket {SENTINEL}"
    assert (await db.get(Commit, ids["c"])).message == f"commit {SENTINEL}"
    shares = (await db.execute(select(func.count()).select_from(ClientPortalLink))).scalar()
    assert shares >= 1
    live = (await db.execute(select(ClientPortalLink.revoked_at).where(ClientPortalLink.id == share["id"]))).scalar_one()
    assert live is None
