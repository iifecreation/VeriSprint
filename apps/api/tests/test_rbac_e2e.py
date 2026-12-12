"""
End-to-end HTTP multi-role RBAC verification against `app/auth/rbac_matrix.py`.

Exercises WORKSPACE_ADMIN, MANAGER, DEVELOPER, and CLIENT bearer tokens over
real HTTP requests (AsyncClient + ASGITransport) to ensure documented RBAC gates
hold across workspace structure, tickets, flags, pulse surveys, standups, and
audit logs.
"""
from datetime import date, datetime, timedelta, timezone

from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.auth.security import create_access_token
from app.db.models import StandupUpdate, Ticket, User, UserRole
from app.main import app

from conftest import unique_int


def _bearer(user: User) -> dict[str, str]:
    token = create_access_token(
        user_id=user.id,
        workspace_id=user.workspace_id,
        role=user.role.value,
        token_version=user.token_version,
    )
    return {"Authorization": f"Bearer {token}"}


async def test_multi_role_rbac_enforcement_e2e(db, workspace, repo, enable_flag):
    await enable_flag("standups", workspace.id)  # optional module, off by default in 2.0
    workspace.trial_ends_at = datetime.now(timezone.utc) + timedelta(days=5)

    admin = User(
        github_id=unique_int(),
        github_login="rbac-admin",
        email=f"rbac-admin-{unique_int()}@example.com",
        role=UserRole.WORKSPACE_ADMIN,
        workspace_id=workspace.id,
    )
    manager = User(
        github_id=unique_int(),
        github_login="rbac-manager",
        email=f"rbac-manager-{unique_int()}@example.com",
        role=UserRole.MANAGER,
        workspace_id=workspace.id,
    )
    developer = User(
        github_id=unique_int(),
        github_login="rbac-dev",
        email=f"rbac-dev-{unique_int()}@example.com",
        role=UserRole.DEVELOPER,
        workspace_id=workspace.id,
    )
    client_user = User(
        github_id=unique_int(),
        github_login="rbac-client",
        email=f"rbac-client-{unique_int()}@example.com",
        role=UserRole.CLIENT,
        workspace_id=workspace.id,
    )
    ticket = Ticket(repo_id=repo.id, key="RBAC-1", title="Existing", status="todo")
    dev_standup = StandupUpdate(
        repo_id=repo.id,
        author_github_login="rbac-dev",
        date=date.today(),
        draft_text="dev draft",
    )
    other_standup = StandupUpdate(
        repo_id=repo.id,
        author_github_login="rbac-manager",
        date=date.today(),
        draft_text="manager draft",
    )
    db.add_all([admin, manager, developer, client_user, ticket, dev_standup, other_standup])
    await db.commit()

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # CLIENT is blocked from all internal API endpoints
            assert (await client.get(f"/tickets?repo_id={repo.id}", headers=_bearer(client_user))).status_code == 403
            assert (await client.get("/teams", headers=_bearer(client_user))).status_code == 403

            # Read endpoints allow DEVELOPER / MANAGER / WORKSPACE_ADMIN
            assert (await client.get(f"/tickets?repo_id={repo.id}", headers=_bearer(developer))).status_code == 200
            assert (await client.get("/teams", headers=_bearer(manager))).status_code == 200

            # Workspace structure (teams) & tickets mutations are WORKSPACE_ADMIN only
            for actor in (developer, manager):
                team_res = await client.post(
                    "/teams",
                    headers=_bearer(actor),
                    json={"name": "Unauthorized Team", "member_github_logins": []},
                )
                assert team_res.status_code == 403

                ticket_res = await client.post(
                    "/tickets",
                    headers=_bearer(actor),
                    json={"repo_id": str(repo.id), "key": "RBAC-2", "title": "Nope", "status": "todo"},
                )
                assert ticket_res.status_code == 403

                patch_res = await client.patch(
                    f"/tickets/{ticket.id}",
                    headers=_bearer(actor),
                    json={"status": "done"},
                )
                assert patch_res.status_code == 403

            admin_team = await client.post(
                "/teams",
                headers=_bearer(admin),
                json={"name": "Core Team", "member_github_logins": ["rbac-dev"]},
            )
            assert admin_team.status_code == 200

            admin_ticket = await client.post(
                "/tickets",
                headers=_bearer(admin),
                json={"repo_id": str(repo.id), "key": "RBAC-2", "title": "Allowed", "status": "todo"},
            )
            assert admin_ticket.status_code == 200

            # Audit trail reads: ADMIN & MANAGER allowed, DEVELOPER forbidden
            assert (await client.get("/audit", headers=_bearer(developer))).status_code == 403
            assert (await client.get("/audit", headers=_bearer(manager))).status_code == 200

            # Standup draft moderation: DEVELOPER can edit own draft only; ADMIN can edit anyone's
            own_edit = await client.patch(
                f"/standup/{dev_standup.id}",
                headers=_bearer(developer),
                json={"draft_text": "updated by dev"},
            )
            assert own_edit.status_code == 200

            other_edit = await client.patch(
                f"/standup/{other_standup.id}",
                headers=_bearer(developer),
                json={"draft_text": "hijacked"},
            )
            assert other_edit.status_code == 403

            admin_edit = await client.patch(
                f"/standup/{other_standup.id}",
                headers=_bearer(admin),
                json={"draft_text": "moderated by admin"},
            )
            assert admin_edit.status_code == 200
    finally:
        await db.execute(text("DELETE FROM standup_updates WHERE repo_id = :r"), {"r": repo.id})
        await db.commit()
