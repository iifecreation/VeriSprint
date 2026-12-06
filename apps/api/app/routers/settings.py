"""Workspace settings — white-label branding for the Client Portal, and the inputs the ROI calculator uses."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit_for_user
from app.auth import rbac_matrix
from app.auth.dependencies import ensure_workspace_access, get_workspace_for_user, require_role
from app.db.models import User, Workspace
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


@router.delete("/workspace")
async def erase_current_workspace(
    confirm: bool = False,
    workspace_id: UUID | None = None,
    user: User = Depends(require_role(*rbac_matrix.write_roles("workspace_settings"))),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Self-serve GDPR/CCPA erasure of the workspace's operational data."""
    target_id = workspace_id or user.workspace_id
    if target_id is None:
        raise HTTPException(status_code=400, detail="Your account isn't attached to a workspace")
    ensure_workspace_access(user, target_id)
    if not confirm:
        raise HTTPException(status_code=400, detail="Pass confirm=true to permanently erase workspace data")
    workspace = await db.get(Workspace, target_id)
    if workspace is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    summary = await erase_workspace_data(
        db, workspace_id=workspace.id, actor=user.email or user.github_login or str(user.id)
    )
    return {"erased": True, "workspace_id": str(workspace.id), **summary}
