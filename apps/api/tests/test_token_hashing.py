"""Finding S1: MCP/agent and SCIM bearer tokens are stored only as digests.

A database read must never yield a working credential, the token returned
on rotation must authenticate, and the stored digest itself must not.
"""
import uuid
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import text

from app.auth.security import hash_api_token
from app.db.models import User, UserRole, Workspace, WorkspaceSSOConfig
from app.mcp_server import _workspace_for_token
from app.routers.mcp_config import rotate_mcp_token
from app.routers.scim import _authenticate_scim
from app.routers.sso_config import rotate_scim_token


def _admin(workspace) -> User:
    return User(workspace_id=workspace.id, email=f"tok-admin-{uuid4().hex[:8]}@example.com", role=UserRole.WORKSPACE_ADMIN)


async def test_rotated_mcp_token_is_stored_as_digest_and_authenticates(db, workspace):
    admin = _admin(workspace)
    db.add(admin)
    await db.commit()

    token = (await rotate_mcp_token(admin=admin, db=db))["mcp_token"]

    stored = (await db.get(Workspace, workspace.id)).mcp_token_hash
    assert stored == hash_api_token(token)
    assert token not in stored  # plaintext never persisted

    found = await _workspace_for_token(token)
    assert found.id == workspace.id

    with pytest.raises(ValueError):  # the digest is not itself a credential
        await _workspace_for_token(stored)


async def test_rotated_scim_token_is_stored_as_digest_and_authenticates(db, workspace):
    admin = _admin(workspace)
    db.add(admin)
    db.add(WorkspaceSSOConfig(
        id=uuid.uuid4(), workspace_id=workspace.id, issuer="https://idp.example.com",
        client_id="c", client_secret="s", enabled=True,
    ))
    await db.commit()

    token = (await rotate_scim_token(admin=admin, db=db))["scim_token"]

    config = (await db.execute(
        WorkspaceSSOConfig.__table__.select().where(WorkspaceSSOConfig.workspace_id == workspace.id)
    )).one()
    assert config.scim_token_hash == hash_api_token(token)

    ok = await _authenticate_scim(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db)
    assert ok.workspace_id == workspace.id

    try:
        with pytest.raises(HTTPException) as exc:
            await _authenticate_scim(
                HTTPAuthorizationCredentials(scheme="Bearer", credentials=config.scim_token_hash), db
            )
        assert exc.value.status_code == 401
    finally:
        # The shared `workspace` fixture doesn't know about SSO configs.
        await db.execute(text("DELETE FROM workspace_sso_configs WHERE workspace_id = :w"), {"w": workspace.id})
        await db.commit()
