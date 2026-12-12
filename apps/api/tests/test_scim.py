"""
PATCH /scim/v2/Users/{id} — regression test for a bug found during manual QA:
deactivation only recognized `{"op": "replace", "path": "active", "value": false}`
and silently ignored the equally-valid RFC 7644 §3.5.2 form with no `path`
(`{"op": "replace", "value": {"active": false}}`) — the form Okta's own SCIM
connector sends for this exact operation. A real IdP deprovisioning a former
employee through Okta would get a 200 OK with the account left fully active.

HTTP-level tests (httpx against the live ASGI app), not direct function
calls — the bug is about parsing the real wire-format request body, which a
direct call to the handler with a hand-built dict bypasses.
"""
import secrets
import uuid

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.auth.security import hash_api_token
from app.db.models import WorkspaceSSOConfig
from app.main import app


@pytest_asyncio.fixture
async def scim_config(db, workspace):
    token = secrets.token_urlsafe(24)
    config = WorkspaceSSOConfig(
        id=uuid.uuid4(), workspace_id=workspace.id,
        issuer="https://test-idp.example.com", client_id="test-client", client_secret="x",
        enabled=True, scim_token_hash=hash_api_token(token),
    )
    db.add(config)
    await db.commit()

    yield config, token

    await db.execute(text("DELETE FROM workspace_sso_configs WHERE id = :id"), {"id": config.id})
    await db.commit()


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_user(client: AsyncClient, token: str, username: str) -> str:
    res = await client.post(
        "/scim/v2/Users",
        headers=_auth(token),
        json={"schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"], "userName": username, "active": True},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def _delete_user(db, user_id: str) -> None:
    # Deactivation nulls workspace_id by design (see patch_scim_user), so a
    # deactivated test user falls outside the `workspace` fixture's
    # workspace_id-scoped cleanup and would otherwise leak between runs
    # (and collide on the unique-by-email check in create_scim_user).
    await db.execute(text("DELETE FROM audit_log_entries WHERE entity_id = :id"), {"id": user_id})
    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
    await db.commit()


async def test_missing_and_invalid_scim_token_are_rejected(scim_config):
    _config, _token = scim_config
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res_no_auth = await client.get("/scim/v2/Users")
        res_bad_auth = await client.get("/scim/v2/Users", headers=_auth("not-a-real-token"))
    assert res_no_auth.status_code == 401
    assert res_bad_auth.status_code == 401


async def test_deactivate_with_okta_style_no_path_complex_value(db, scim_config):
    """The exact payload that triggered the bug: {"op": "replace", "value":
    {"active": false}} with no top-level "path" key."""
    _config, token = scim_config
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        user_id = await _create_user(client, token, "okta-style-deactivate@example.com")

        patch_res = await client.patch(
            f"/scim/v2/Users/{user_id}",
            headers=_auth(token),
            json={
                "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
                "Operations": [{"op": "replace", "value": {"active": False}}],
            },
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["active"] is False

        # Deactivation removes workspace membership (real revocation), so a
        # follow-up GET scoped to this workspace's SCIM token correctly 404s.
        get_res = await client.get(f"/scim/v2/Users/{user_id}", headers=_auth(token))
    assert get_res.status_code == 404
    await _delete_user(db, user_id)


async def test_deactivate_with_scalar_path_form_still_works(db, scim_config):
    """The pre-existing, already-documented form — must not regress."""
    _config, token = scim_config
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        user_id = await _create_user(client, token, "scalar-path-deactivate@example.com")

        patch_res = await client.patch(
            f"/scim/v2/Users/{user_id}",
            headers=_auth(token),
            json={
                "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
                "Operations": [{"op": "replace", "path": "active", "value": False}],
            },
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["active"] is False
    await _delete_user(db, user_id)
