"""Human review and adjudication of requirement verdicts (spec §18, ADR-0007).

The verification engine can flag a verdict for human review, but only an
authenticated reviewer can confirm it, override it or ask for a recheck. Every
decision needs a written reason and is stored append-only. An override also
writes a new `manual` verification so the engine's result stays in the history.
This never authorizes payment or deployment.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit_for_user
from app.auth import rbac_matrix
from app.auth.dependencies import ensure_workspace_access, get_internal_user, require_role
from app.billing_access import require_active_access
from app.db.models import (
    AssuranceProject,
    ProjectRequirement,
    RequirementVerification,
    User,
    VerdictReview,
)
from app.db.session import get_db
from app.verification.contract import latest_by_requirement
from app.verification.contract import view as contract_view

router = APIRouter(prefix="/assurance", tags=["verdict-review"], dependencies=[Depends(require_active_access)])

STATUSES = {"verified", "partial", "contradicted", "missing", "inconclusive", "unverifiable"}
_reviewer = require_role(*rbac_matrix.write_roles("milestone_decisions"))


class ReviewIn(BaseModel):
    decision: str = Field(pattern="^(confirm|override|request_recheck)$")
    reason: str = Field(min_length=10, max_length=2000)
    final_status: str | None = None


class ReviewOut(BaseModel):
    id: UUID
    verification_id: UUID
    requirement_id: UUID
    reviewer_user_id: UUID
    decision: str
    original_status: str
    final_status: str | None
    reason: str


class QueueItem(BaseModel):
    verification_id: UUID
    requirement_id: UUID
    key: str
    title: str
    status: str
    engine_version: str | None
    review_reasons: list[str]
    security_critical: bool


def _details(v: RequirementVerification) -> dict:
    return v.verdict_details_json if isinstance(v.verdict_details_json, dict) else {}


def _out(r: VerdictReview) -> ReviewOut:
    return ReviewOut(id=r.id, verification_id=r.verification_id, requirement_id=r.requirement_id,
                     reviewer_user_id=r.reviewer_user_id, decision=r.decision, original_status=r.original_status,
                     final_status=r.final_status, reason=r.reason)


async def _latest(db: AsyncSession, requirement_id: UUID) -> RequirementVerification | None:
    rows = (await db.execute(
        select(RequirementVerification).where(RequirementVerification.requirement_id == requirement_id)
    )).scalars().all()
    return latest_by_requirement(rows).get(requirement_id)


async def _requirement_for_user(db: AsyncSession, requirement_id: UUID, user: User) -> ProjectRequirement:
    req = await db.get(ProjectRequirement, requirement_id)
    project = await db.get(AssuranceProject, req.project_id) if req is not None else None
    if req is None or project is None:
        raise HTTPException(status_code=404, detail="Requirement not found")
    ensure_workspace_access(user, project.workspace_id)  # other tenants get the same 404/403 as a missing row
    return req


@router.post("/verifications/{verification_id}/reviews", response_model=ReviewOut, status_code=201)
async def review_verdict(
    verification_id: UUID, payload: ReviewIn,
    user: User = Depends(_reviewer), db: AsyncSession = Depends(get_db),
) -> ReviewOut:
    ver = await db.get(RequirementVerification, verification_id)
    if ver is None:
        raise HTTPException(status_code=404, detail="Verification not found")
    req = await _requirement_for_user(db, ver.requirement_id, user)
    latest = await _latest(db, req.id)
    if latest is None or latest.id != ver.id:
        raise HTTPException(status_code=409, detail="This verdict is out of date. Review the latest result.")

    final: str | None = None
    if payload.decision == "override":
        final = (payload.final_status or "").lower()
        if final not in STATUSES:
            raise HTTPException(status_code=422, detail="An override needs a valid final_status.")
        if final == ver.status:
            raise HTTPException(status_code=422, detail="The override matches the current verdict; confirm it instead.")
        if final == "verified":
            trace = " ".join(_details(ver).get("rule_trace", []))
            if ver.status not in ("partial", "inconclusive") or "R2:" in trace or "R4:" in trace:
                raise HTTPException(
                    status_code=422,
                    detail="A contradicted, missing or runtime-failed verdict can't be overridden to verified. "
                           "Fix the work and request a recheck.")
    elif payload.final_status is not None:
        raise HTTPException(status_code=422, detail="final_status is only valid for an override.")

    review = VerdictReview(workspace_id=ver.workspace_id or user.workspace_id, verification_id=ver.id,
                           requirement_id=req.id, reviewer_user_id=user.id, decision=payload.decision,
                           original_status=ver.status, final_status=final, reason=payload.reason.strip())
    db.add(review)
    if final is not None:
        db.add(RequirementVerification(
            requirement_id=req.id, status=final, confidence_band="high", score=0, method="manual",
            rationale=f"Human override by reviewer: {payload.reason.strip()}", evidence_item_ids=[],
            matched_files=ver.matched_files or [], gaps=ver.gaps or [], engine_version="manual",
            verdict_details_json={"overrides_verification_id": str(ver.id), "original_status": ver.status},
        ))
    await db.flush()
    await record_audit_for_user(
        db, user=user, action=f"assurance.verdict_{payload.decision}", entity_type="requirement_verification",
        entity_id=str(ver.id), after={"requirement_id": str(req.id), "original_status": ver.status, "final_status": final})
    await db.commit()
    await db.refresh(review)
    return _out(review)


@router.get("/requirements/{requirement_id}/reviews", response_model=list[ReviewOut])
async def list_reviews(
    requirement_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db),
) -> list[ReviewOut]:
    await _requirement_for_user(db, requirement_id, user)
    rows = (await db.execute(select(VerdictReview).where(VerdictReview.requirement_id == requirement_id)
                             .order_by(VerdictReview.created_at.asc(), VerdictReview.id.asc()))).scalars().all()
    return [_out(r) for r in rows]


@router.get("/projects/{project_id}/review-queue", response_model=list[QueueItem])
async def review_queue(
    project_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db),
) -> list[QueueItem]:
    project = await db.get(AssuranceProject, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Assurance project not found")
    ensure_workspace_access(user, project.workspace_id)
    reqs = (await db.execute(select(ProjectRequirement).where(
        ProjectRequirement.project_id == project_id, ProjectRequirement.retired_at.is_(None))
        .order_by(ProjectRequirement.key.asc()))).scalars().all()
    queue: list[QueueItem] = []
    for req in reqs:
        ver = await _latest(db, req.id)
        if ver is None or ver.method == "manual":
            continue
        d = _details(ver)
        shown = contract_view(ver)
        if not shown.needs_human_review:
            continue
        reviewed = (await db.execute(select(VerdictReview.id).where(VerdictReview.verification_id == ver.id).limit(1))
                    ).scalar_one_or_none()
        if reviewed is not None:
            continue
        queue.append(QueueItem(verification_id=ver.id, requirement_id=req.id, key=req.key, title=req.title,
                               status=ver.status, engine_version=ver.engine_version,
                               review_reasons=shown.review_reasons or ["The engine abstained (blocked)."],
                               security_critical=bool(d.get("security_critical"))))
    return queue
