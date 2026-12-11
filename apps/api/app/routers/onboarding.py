"""Onboarding (VS-01): a checklist computed from stored state, plus the three
choices only onboarding makes — use case, which repositories to analyse, and
confirming the history import. Retrying a failed import lives here too.

Entitlement is enforced on the server: a free workspace can't select more
repositories than its plan analyses, and imports are queued only for repos
inside the plan (app.workers.ingestion.plan_allowed_repo_ids)."""
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit_for_user
from app.auth import rbac_matrix
from app.auth.dependencies import get_internal_user, require_role
from app.billing_access import require_active_access
from app.db.models import Repo, User, Workspace
from app.db.session import get_db
from app.onboarding import USE_CASES, build_onboarding, plan_repo_cap
from app.queue.outbox import flush_outbox_events
from app.schemas import OnboardingOut
from app.workers.ingestion import queue_history_imports, repo_within_plan

router = APIRouter(prefix="/onboarding", tags=["onboarding"], dependencies=[Depends(require_active_access)])
_admin = require_role(*rbac_matrix.write_roles("integrations"))


class UseCaseIn(BaseModel):
    use_case: str


class RepoSelectionIn(BaseModel):
    repo_ids: list[UUID]


async def _workspace(user: User, db: AsyncSession) -> Workspace:
    workspace = await db.get(Workspace, user.workspace_id) if user.workspace_id else None
    if workspace is None:
        raise HTTPException(404, "No workspace")
    return workspace


async def _state(db: AsyncSession, workspace: Workspace) -> OnboardingOut:
    return OnboardingOut.model_validate(await build_onboarding(db, workspace), from_attributes=True)


@router.get("", response_model=OnboardingOut)
async def get_onboarding(user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)) -> OnboardingOut:
    return await _state(db, await _workspace(user, db))


@router.put("/use-case", response_model=OnboardingOut)
async def set_use_case(body: UseCaseIn, user: User = Depends(_admin), db: AsyncSession = Depends(get_db)) -> OnboardingOut:
    if body.use_case not in USE_CASES:
        raise HTTPException(422, f"use_case must be one of: {', '.join(USE_CASES)}")
    workspace = await _workspace(user, db)
    before = workspace.use_case
    workspace.use_case = body.use_case
    await record_audit_for_user(db, user=user, action="onboarding.use_case_set", entity_type="workspace",
                                entity_id=str(workspace.id), before={"use_case": before}, after={"use_case": body.use_case})
    await db.commit()
    return await _state(db, workspace)


@router.put("/repos", response_model=OnboardingOut)
async def select_repos(body: RepoSelectionIn, user: User = Depends(_admin), db: AsyncSession = Depends(get_db)) -> OnboardingOut:
    workspace = await _workspace(user, db)
    repos = list((await db.execute(
        select(Repo).where(Repo.workspace_id == workspace.id, Repo.is_active.is_(True)).with_for_update()
    )).scalars().all())
    wanted = set(body.repo_ids)
    known = {r.id for r in repos}
    if not wanted:
        raise HTTPException(422, "Select at least one repository.")
    if wanted - known:
        raise HTTPException(404, "One or more repositories aren't connected to this workspace.")
    cap = plan_repo_cap(workspace)
    if cap is not None and len(wanted) > cap:
        raise HTTPException(422, f"Your plan analyses up to {cap} repositor{'y' if cap == 1 else 'ies'}. "
                                 f"Select {cap} or fewer, or upgrade.")
    before = sorted(r.full_name for r in repos if r.analysis_enabled)
    for r in repos:
        r.analysis_enabled = r.id in wanted
        if not r.analysis_enabled and r.import_status in ("not_started", "not_in_plan"):
            r.import_status = "not_started"
    await db.flush()
    events = await queue_history_imports(db, workspace, repos) if workspace.import_confirmed_at else []
    await record_audit_for_user(db, user=user, action="onboarding.repos_selected", entity_type="workspace",
                                entity_id=str(workspace.id), before={"selected": before},
                                after={"selected": sorted(r.full_name for r in repos if r.analysis_enabled)})
    await db.commit()
    await flush_outbox_events(db, events)
    return await _state(db, workspace)


@router.post("/import", response_model=OnboardingOut)
async def confirm_import(user: User = Depends(_admin), db: AsyncSession = Depends(get_db)) -> OnboardingOut:
    workspace = await _workspace(user, db)
    repos = list((await db.execute(
        select(Repo).where(Repo.workspace_id == workspace.id, Repo.is_active.is_(True))
    )).scalars().all())
    selected = [r for r in repos if r.analysis_enabled]
    if not selected:
        raise HTTPException(409, "Select at least one repository before importing.")
    cap = plan_repo_cap(workspace)
    if cap is not None and len(selected) > cap:
        raise HTTPException(409, f"More repositories are selected than your plan analyses ({cap}). Choose which first.")
    first = workspace.import_confirmed_at is None
    if first:
        workspace.import_confirmed_at = datetime.now(timezone.utc)
    events = await queue_history_imports(db, workspace, repos)
    if first:
        await record_audit_for_user(db, user=user, action="onboarding.import_confirmed", entity_type="workspace",
                                    entity_id=str(workspace.id), after={"repos": sorted(r.full_name for r in selected)})
    await db.commit()
    await flush_outbox_events(db, events)
    return await _state(db, workspace)


@router.post("/repos/{repo_id}/import", response_model=OnboardingOut)
async def retry_import(repo_id: UUID, user: User = Depends(_admin), db: AsyncSession = Depends(get_db)) -> OnboardingOut:
    workspace = await _workspace(user, db)
    repo = await db.get(Repo, repo_id, with_for_update=True)
    if repo is None or repo.workspace_id != workspace.id or not repo.is_active:
        raise HTTPException(404, "Repository not found")
    if workspace.import_confirmed_at is None:
        raise HTTPException(409, "Confirm the import first.")
    if not await repo_within_plan(db, repo):
        raise HTTPException(409, "This repository isn't selected, or is outside your plan.")
    if repo.import_status in ("queued", "running"):
        raise HTTPException(409, "An import for this repository is already in progress.")
    if repo.import_status == "done":
        raise HTTPException(409, "This repository is already imported.")
    events = await queue_history_imports(db, workspace, [repo])
    await record_audit_for_user(db, user=user, action="onboarding.import_retried", entity_type="repo",
                                entity_id=str(repo.id), repo_id=repo.id)
    await db.commit()
    await flush_outbox_events(db, events)
    return await _state(db, workspace)
