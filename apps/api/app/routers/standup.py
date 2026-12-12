"""Auto-drafted standup updates (Step 6) — one person, one day, built from real commits.

RBAC (rbac_matrix "standup_drafts"): the draft text is the *author's own*
write surface — DEVELOPER and MANAGER may edit/delete only the drafts whose
`author_github_login` matches their own `User.github_login` (StandupUpdate
has no user_id; the GitHub login is the person key, per its model
docstring), and only WORKSPACE_ADMIN may edit/delete anyone's (content
moderation is workspace management). `generate` follows the same line:
non-admins can only generate their own standup.
"""
from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import (
    ensure_workspace_access, get_internal_user, get_repo_for_user, is_workspace_admin, require_feature_flag,
)
from app.db.models import Repo, StandupUpdate, User
from app.db.session import get_db
from app.queue.client import enqueue
from app.schemas import StandupDraftUpdate, StandupUpdateOut
from app.billing_access import require_active_access

# Standups are an optional legacy module in VeriSprint 2.0 (hidden by default).
router = APIRouter(
    prefix="/standup", tags=["standup"],
    dependencies=[Depends(require_active_access), Depends(require_feature_flag("standups"))],
)


async def _draft_for_user(
    standup_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> StandupUpdate:
    draft = await db.get(StandupUpdate, standup_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Standup draft not found")
    repo = await db.get(Repo, draft.repo_id)
    if repo is not None:
        ensure_workspace_access(user, repo.workspace_id)
    return draft


def _may_touch_draft(user: User, draft: StandupUpdate) -> bool:
    """Own-draft rule: non-admins are limited to drafts authored under their
    own GitHub login; WORKSPACE_ADMIN may moderate any draft in the workspace."""
    return is_workspace_admin(user) or draft.author_github_login == user.github_login


@router.get("", response_model=list[StandupUpdateOut])
async def list_standups(
    day: date, repo: Repo = Depends(get_repo_for_user), db: AsyncSession = Depends(get_db)
) -> list[StandupUpdate]:
    result = await db.execute(
        select(StandupUpdate).where(
            StandupUpdate.repo_id == repo.id,
            StandupUpdate.date == day,
        )
    )
    return list(result.scalars().all())


@router.post("/generate")
async def generate_standup(
    author_github_login: str,
    day: date,
    repo: Repo = Depends(get_repo_for_user),
    user: User = Depends(get_internal_user),
) -> dict:
    """Kick off the standup generator worker for one person/one day (idempotent).
    Non-admins may only draft their own standup — same own-person rule as
    the edit/delete endpoints below."""
    if not is_workspace_admin(user) and author_github_login != user.github_login:
        raise HTTPException(status_code=403, detail="You can only generate your own standup")
    await enqueue("generate_standup", str(repo.id), author_github_login, day.isoformat())
    return {"queued": True}


@router.patch("/{standup_id}", response_model=StandupUpdateOut)
async def edit_standup_draft(
    payload: StandupDraftUpdate,
    draft: StandupUpdate = Depends(_draft_for_user),
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> StandupUpdate:
    if not _may_touch_draft(user, draft):
        # 403, not 404: the draft is in the caller's own workspace, they
        # just aren't its author (or the admin) — hiding it would be
        # misleading since list_standups already shows it to them.
        raise HTTPException(status_code=403, detail="Only the draft's author (or a workspace admin) can edit it")
    draft.draft_text = payload.draft_text
    await db.commit()
    await db.refresh(draft)
    return draft


@router.delete("/{standup_id}")
async def delete_standup_draft(
    draft: StandupUpdate = Depends(_draft_for_user),
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not _may_touch_draft(user, draft):
        raise HTTPException(status_code=403, detail="Only the draft's author (or a workspace admin) can delete it")
    await db.delete(draft)
    await db.commit()
    return {"ok": True}
