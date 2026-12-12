"""Workspace settings — white-label branding for the Client Portal, and the inputs the ROI calculator uses."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit_for_user
from app.auth import rbac_matrix
from app.auth.dependencies import bearer_scheme, get_workspace_for_user, require_role
from app.auth.security import decode_token, verify_password
from app.db.models import User, UserRole, Workspace
from app.db.session import get_db
from app.schemas import WorkspaceSettingsOut, WorkspaceSettingsUpdate
from app.workers.retention import erase_workspace_data

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=WorkspaceSettingsOut)
async def get_settings_endpoint(workspace: Workspace = Depends(get_workspace_for_user)):
    return workspace


@router.put("", response_model=WorkspaceSettingsOut)
async def update_settings_endpoint(
    payload: WorkspaceSettingsUpdate,
    workspace: Workspace = Depends(get_workspace_for_user),
    user: User = Depends(require_role(*rbac_matrix.write_roles("workspace_settings"))),
    db: AsyncSession = Depends(get_db),
):
    before = {
        "name": workspace.name,
        "logo_url": workspace.logo_url,
        "primary_color_hex": workspace.primary_color_hex,
        "avg_standup_minutes": workspace.avg_standup_minutes,
        "hourly_rate_usd": workspace.hourly_rate_usd,
    }
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(workspace, field, value)
    await db.flush()
    await record_audit_for_user(
        db, user=user, action="workspace.settings_updated", entity_type="workspace",
        entity_id=str(workspace.id), before=before, after=updates,
    )
    await db.commit()
    await db.refresh(workspace)
    return workspace


ERASE_REAUTH_SECONDS = 10 * 60


class WorkspaceEraseRequest(BaseModel):
    # Typed on the server, not only in the browser, so a script, a misclick
    # or a stolen session can't erase a workspace with one empty request.
    confirm_workspace_name: str = Field(min_length=1, max_length=255)
    # Required for accounts with a password. Accounts that sign in with
    # GitHub or SSO must instead have signed in within ERASE_REAUTH_SECONDS.
    password: str | None = Field(default=None, max_length=1024)


@router.delete("/workspace", deprecated=True)
async def erase_current_workspace_legacy() -> dict:
    """Retired: erasure now needs the typed workspace name and re-authentication."""
    raise HTTPException(status_code=410, detail="Use POST /settings/workspace/erase with the workspace name and your password.")


@router.post("/workspace/erase")
async def erase_current_workspace(
    payload: WorkspaceEraseRequest,
    request: Request,
    user: User = Depends(require_role(UserRole.OWNER)),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Self-serve GDPR/CCPA erasure of the workspace's operational data (R10):
    owner only, typed workspace name, and a fresh proof of identity."""
    if user.workspace_id is None:
        raise HTTPException(status_code=400, detail="Your account isn't attached to a workspace")
    workspace = await db.get(Workspace, user.workspace_id)
    if workspace is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    claims = decode_token(credentials.credentials, expected_type="access") if credentials else {}

    async def deny(reason: str, status_code: int, detail: str) -> HTTPException:
        await record_audit_for_user(db, user=user, action="workspace.erase_denied", entity_type="workspace",
                                    entity_id=str(workspace.id), after={"reason": reason})
        await db.commit()
        return HTTPException(status_code=status_code, detail=detail)

    if claims.get("impersonated_by"):
        raise await deny("impersonated_session", 403, "Erasure can't be done from an operator's view-as session.")
    if payload.confirm_workspace_name.strip() != (workspace.name or "").strip():
        raise await deny("name_mismatch", 400, "Type the workspace name exactly to confirm erasure.")
    if user.password_hash:
        if not payload.password or not verify_password(payload.password, user.password_hash):
            raise await deny("bad_password", 403, "Your password is incorrect.")
    else:
        auth_time = claims.get("auth_time")
        now = int(datetime.now(timezone.utc).timestamp())
        if not isinstance(auth_time, int) or now - auth_time > ERASE_REAUTH_SECONDS:
            raise await deny("stale_sign_in", 403,
                             "For your security, sign out and sign in again, then erase within 10 minutes.")
    summary = await erase_workspace_data(
        db, workspace_id=workspace.id, actor=user.email or user.github_login or str(user.id)
    )
    return {"erased": True, "workspace_id": str(workspace.id), **summary}
