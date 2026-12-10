"""2.0 roles over real HTTP (findings S4, S5; acceptance A08).

- OWNER passes every admin gate; only owners grant/change/remove owner.
- REVIEWER (and owner/admin) record milestone decisions; DEVELOPER cannot.
- VIEWER can read but every mutating request is rejected, including
  routes that are only guarded by get_internal_user.
"""
from uuid import uuid4

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from app.auth.security import create_access_token
from app.db.models import AssuranceProject, User, UserRole
from app.main import app
from app.routers.auth import _ensure_owner_rules


def _bearer(user: User) -> dict[str, str]:
    token = create_access_token(
        user_id=user.id, workspace_id=user.workspace_id, role=user.role.value, token_version=user.token_version
    )
    return {"Authorization": f"Bearer {token}"}


def _user(workspace, role: UserRole, tag: str) -> User:
    return User(email=f"r2-{tag}-{uuid4().hex[:8]}@example.com", role=role, workspace_id=workspace.id)


@pytest.fixture
async def people(db, workspace, repo):
    users = {
        "owner": _user(workspace, UserRole.OWNER, "owner"),
        "admin": _user(workspace, UserRole.WORKSPACE_ADMIN, "admin"),
        "reviewer": _user(workspace, UserRole.REVIEWER, "reviewer"),
        "developer": _user(workspace, UserRole.DEVELOPER, "dev"),
        "viewer": _user(workspace, UserRole.VIEWER, "viewer"),
    }
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Milestone 1", contractor_name="Acme")
    db.add_all([*users.values(), project])
    await db.commit()
    return users, project


async def test_milestone_decision_is_reviewer_owner_admin_only(people):
    users, project = people
    url = f"/assurance/projects/{project.id}/milestone-decision"
    body = {"decision": "changes_requested", "notes": "Refund flow untested"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for role in ("developer", "viewer"):
            r = await client.post(url, json=body, headers=_bearer(users[role]))
            assert r.status_code == 403, (role, r.text)
        for role in ("reviewer", "owner", "admin"):
            r = await client.post(url, json=body, headers=_bearer(users[role]))
            assert r.status_code == 200, (role, r.text)
            assert r.json()["approval_status"] == "changes_requested"


async def test_viewer_reads_but_cannot_mutate(people, repo):
    users, project = people
    viewer = _bearer(users["viewer"])
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/assurance/projects", params={"repo_id": str(repo.id)}, headers=viewer)
        assert r.status_code == 200 and [p["id"] for p in r.json()] == [str(project.id)]
        assert (await client.get(f"/assurance/projects/{project.id}", headers=viewer)).status_code == 200
        # Guarded only by get_internal_user: rejected centrally on method.
        r = await client.post(
            "/assurance/projects", headers=viewer, json={"repo_id": str(repo.id), "name": "Viewer attempt"}
        )
        assert r.status_code == 403
        assert "read-only" in r.json()["detail"]
        # Admin-only route: not reachable either.
        assert (await client.get("/auth/users", headers=viewer)).status_code == 403


async def test_owner_passes_admin_gates_and_protects_owner_role(people):
    users, _ = people
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/auth/users", headers=_bearer(users["owner"]))).status_code == 200
        assert (await client.get("/auth/users", headers=_bearer(users["admin"]))).status_code == 200
        assert (await client.get("/auth/users", headers=_bearer(users["reviewer"]))).status_code == 403

        admin_h = _bearer(users["admin"])
        # Admin cannot touch the owner, or create another owner.
        r = await client.patch(f"/auth/users/{users['owner'].id}/role", headers=admin_h, json={"role": "developer"})
        assert r.status_code == 403
        r = await client.patch(f"/auth/users/{users['developer'].id}/role", headers=admin_h, json={"role": "owner"})
        assert r.status_code == 403
        r = await client.delete(f"/auth/users/{users['owner'].id}", headers=admin_h)
        assert r.status_code == 403
        # Admin can still manage non-owner roles.
        r = await client.patch(f"/auth/users/{users['developer'].id}/role", headers=admin_h, json={"role": "reviewer"})
        assert r.status_code == 200 and r.json()["role"] == "reviewer"

        # Owner can make the admin a co-owner.
        r = await client.patch(
            f"/auth/users/{users['admin'].id}/role", headers=_bearer(users["owner"]), json={"role": "owner"}
        )
        assert r.status_code == 200 and r.json()["role"] == "owner"


async def test_workspace_never_loses_its_last_owner(db, people):
    users, _ = people
    sole_owner = users["owner"]
    with pytest.raises(HTTPException) as exc:
        await _ensure_owner_rules(db, actor=sole_owner, target=sole_owner, new_role=UserRole.WORKSPACE_ADMIN)
    assert exc.value.status_code == 409
    with pytest.raises(HTTPException) as exc:
        await _ensure_owner_rules(db, actor=sole_owner, target=sole_owner, new_role=None, removing=True)
    assert exc.value.status_code == 409
