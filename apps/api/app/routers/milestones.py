"""Milestones: agreed scope, immutable delivery submissions, verification
checks, reviewer decisions, disputes and rechecks, and scoped client access
(Phase 4, VS-07, A14, A15).

Two routers:
- `router` (internal members). Viewers read only; clients never reach it.
- `client_router` (CLIENT accounts). A client sees only milestones they hold
  an active grant for, with code locations redacted, and may comment and
  dispute. Revoked or expired grants deny every endpoint, PDFs included.

VeriSprint records decisions; it never approves anything itself, moves money
or concludes that anyone acted dishonestly. Every state change is also an
append-only MilestoneEvent and an audit log entry.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assurance_report import redact
from app.audit import record_audit
from app.auth import rbac_matrix
from app.auth.dependencies import ensure_workspace_access, get_current_user, get_internal_user, require_role
from app.billing_access import require_active_access, workspace_has_active_access
from app.db.models import (
    AssuranceProject,
    Commit,
    Milestone,
    MilestoneCheck,
    MilestoneClientAccess,
    MilestoneEvent,
    MilestoneSubmission,
    ReportDocument,
    RequirementBaseline,
    User,
    UserRole,
    Workspace,
)
from app.db.session import get_db
from app.report_pdf import render_pdf
from app.report_shares import report_meta
from app.routers.assurance import MIN_OVERRIDE_REASON, create_report_version, verify_assurance_project
from app.schemas import (
    MilestoneCheckOut,
    MilestoneClientAccessOut,
    MilestoneClientGrant,
    MilestoneCommentCreate,
    MilestoneCreate,
    MilestoneDecisionCreate,
    MilestoneDetailOut,
    MilestoneDisputeCreate,
    MilestoneEventOut,
    MilestoneOut,
    MilestoneRecheckCreate,
    MilestoneSubmissionCreate,
    MilestoneSubmissionOut,
)

router = APIRouter(tags=["milestones"], dependencies=[Depends(require_active_access)])
client_router = APIRouter(prefix="/client/milestones", tags=["client-milestones"])

_SHA = re.compile(r"^[0-9a-f]{7,64}$")
SUBMITTABLE = {"open", "changes_requested", "disputed", "rejected"}
DECIDABLE = {"submitted"}
# Accepting needs an explicit override and reason while the latest check is
# one of these: critical failures (A16) or no static audit run at all.
BLOCKING_READINESS = {"not_ready": "Not Ready", "not_audited": "Not Audited"}
DISPUTABLE = {"submitted", "changes_requested", "accepted", "rejected"}


def _label(user: User) -> str:
    return user.email or user.github_login or str(user.id)


# --------------------------------------------------------------------------- loading and views


async def _project_for(db: AsyncSession, project_id: UUID, user: User) -> AssuranceProject:
    project = await db.get(AssuranceProject, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Assurance project not found")
    ensure_workspace_access(user, project.workspace_id)
    return project


async def _milestone_for(db: AsyncSession, milestone_id: UUID, user: User, *, lock: bool = False) -> Milestone:
    stmt = select(Milestone).where(Milestone.id == milestone_id)
    if lock:
        stmt = stmt.with_for_update()
    milestone = (await db.execute(stmt)).scalar_one_or_none()
    # 404, not 403, across tenants: don't confirm the id exists.
    if milestone is None or milestone.workspace_id != user.workspace_id:
        raise HTTPException(status_code=404, detail="Milestone not found")
    return milestone


def _grant_active(grant: MilestoneClientAccess, now: datetime) -> bool:
    if grant.revoked_at is not None:
        return False
    return grant.expires_at is None or grant.expires_at > now


async def _milestone_for_client(db: AsyncSession, milestone_id: UUID, user: User) -> Milestone:
    """The milestone, if this client holds an active grant for it. Every miss is
    the same 404 so a revoked client learns nothing about what still exists."""
    now = datetime.now(UTC)
    grants = (await db.execute(select(MilestoneClientAccess).where(
        MilestoneClientAccess.milestone_id == milestone_id, MilestoneClientAccess.user_id == user.id))).scalars().all()
    milestone = await db.get(Milestone, milestone_id)
    if milestone is None or milestone.workspace_id != user.workspace_id or not any(_grant_active(g, now) for g in grants):
        raise HTTPException(status_code=404, detail="Milestone not found or your access has ended.")
    return milestone


async def _add_event(db: AsyncSession, milestone: Milestone, user: User, kind: str, *, body: str | None = None,
                     decision: str | None = None, submission_id: UUID | None = None,
                     check_id: UUID | None = None) -> MilestoneEvent:
    ev = MilestoneEvent(milestone_id=milestone.id, kind=kind, body=body, decision=decision,
                        submission_id=submission_id, check_id=check_id, actor_user_id=user.id,
                        actor_label=_label(user), actor_role=user.role.value)
    db.add(ev)
    await db.flush()
    return ev


async def _audit(db: AsyncSession, user: User, milestone: Milestone, action: str, after: dict) -> None:
    await record_audit(db, actor=_label(user), actor_user_id=user.id, action=f"milestone.{action}",
                       entity_type="milestone", entity_id=str(milestone.id), workspace_id=milestone.workspace_id,
                       after={"milestone": milestone.name, **after})


async def _latest_submission(db: AsyncSession, milestone_id: UUID) -> MilestoneSubmission | None:
    return (await db.execute(select(MilestoneSubmission).where(MilestoneSubmission.milestone_id == milestone_id)
                             .order_by(MilestoneSubmission.version.desc()).limit(1))).scalar_one_or_none()


async def _latest_check(db: AsyncSession, submission_id: UUID) -> MilestoneCheck | None:
    return (await db.execute(select(MilestoneCheck).where(MilestoneCheck.submission_id == submission_id)
                             .order_by(MilestoneCheck.attempt.desc()).limit(1))).scalar_one_or_none()


async def _open_recheck_request(db: AsyncSession, milestone_id: UUID) -> bool:
    """A recheck was requested after the most recent check."""
    rows = (await db.execute(select(MilestoneEvent.kind).where(
        MilestoneEvent.milestone_id == milestone_id, MilestoneEvent.kind.in_(("recheck_requested", "checked")))
        .order_by(MilestoneEvent.seq.desc()).limit(1))).scalar()
    return rows == "recheck_requested"


async def _summary(db: AsyncSession, m: Milestone, project_name: str) -> MilestoneOut:
    sub = await _latest_submission(db, m.id)
    check = await _latest_check(db, sub.id) if sub else None
    return MilestoneOut(id=m.id, project_id=m.project_id, project_name=project_name, name=m.name, due_date=m.due_date,
                        contract_ref=m.contract_ref, baseline_version=m.baseline_version, status=m.status,  # type: ignore[arg-type]
                        created_at=m.created_at, latest_readiness=check.readiness if check else None,
                        open_recheck_request=await _open_recheck_request(db, m.id))


async def _detail(db: AsyncSession, m: Milestone, *, for_client: bool) -> MilestoneDetailOut:
    project = await db.get(AssuranceProject, m.project_id)
    base = await _summary(db, m, project.name if project else "")
    subs = (await db.execute(select(MilestoneSubmission).where(MilestoneSubmission.milestone_id == m.id)
                             .order_by(MilestoneSubmission.version.desc()))).scalars().all()
    users = {u.id: u for u in (await db.execute(select(User).where(User.workspace_id == m.workspace_id))).scalars()}
    sub_out = []
    for s in subs:
        rows = (await db.execute(select(MilestoneCheck, ReportDocument).join(
            ReportDocument, ReportDocument.id == MilestoneCheck.report_id).where(MilestoneCheck.submission_id == s.id)
            .order_by(MilestoneCheck.attempt.desc()))).all()
        checks = [MilestoneCheckOut(
            id=c.id, attempt=c.attempt, report_id=r.id, report_version=r.version or 0, input_hash=r.input_hash or "",
            readiness=c.readiness,
            coverage_percent=((r.snapshot_json or {}).get("executive_summary") or {}).get("coverage_percent"),
            reason=c.reason, created_at=c.created_at) for c, r in rows]
        who = users.get(s.submitted_by_user_id) if s.submitted_by_user_id else None
        sub_out.append(MilestoneSubmissionOut(id=s.id, version=s.version, delivery_ref=s.delivery_ref, notes=s.notes,
                                              submitted_by=_label(who) if who else None, created_at=s.created_at,
                                              checks=checks))
    events = (await db.execute(select(MilestoneEvent).where(MilestoneEvent.milestone_id == m.id)
                               .order_by(MilestoneEvent.seq.asc()))).scalars().all()
    access: list[MilestoneClientAccessOut] = []
    if not for_client:
        now = datetime.now(UTC)
        grants = (await db.execute(select(MilestoneClientAccess).where(MilestoneClientAccess.milestone_id == m.id)
                                   .order_by(MilestoneClientAccess.created_at.desc()))).scalars().all()
        access = [MilestoneClientAccessOut(id=g.id, email=(users[g.user_id].email or "") if g.user_id in users else "",
                                           expires_at=g.expires_at, revoked_at=g.revoked_at,
                                           active=_grant_active(g, now), created_at=g.created_at) for g in grants]
    return MilestoneDetailOut(
        **base.model_dump(), submissions=sub_out, client_access=access,
        events=[MilestoneEventOut(id=e.id, kind=e.kind, decision=e.decision, body=e.body, actor_label=e.actor_label,
                                  actor_role=e.actor_role, submission_id=e.submission_id, check_id=e.check_id,
                                  created_at=e.created_at)
                for e in events if not (for_client and e.kind.startswith("client_access"))],
    )


# --------------------------------------------------------------------------- checks


async def _run_check(db: AsyncSession, milestone: Milestone, submission: MilestoneSubmission, user: User,
                     reason: str | None) -> MilestoneCheck:
    """Verify the project's requirements and freeze the result as a report
    version, then record it as the submission's next attempt."""
    project = await db.get(AssuranceProject, milestone.project_id)
    assert project is not None
    await verify_assurance_project(project.id, user=user, db=db)  # commits its own results
    milestone = await _milestone_for(db, milestone.id, user, lock=True)
    report = await create_report_version(db, project, user)
    readiness = (report.snapshot_json or {}).get("executive_summary", {}).get("readiness_status", "unknown")
    attempt = (await db.execute(select(func.max(MilestoneCheck.attempt))
                                .where(MilestoneCheck.submission_id == submission.id))).scalar() or 0
    check = MilestoneCheck(submission_id=submission.id, attempt=attempt + 1, report_id=report.id,
                           readiness=readiness, reason=reason, triggered_by_user_id=user.id)
    db.add(check)
    await db.flush()
    await _add_event(db, milestone, user, "checked", submission_id=submission.id, check_id=check.id,
                     body=f"Check {check.attempt} of submission {submission.version}: readiness {readiness}, "
                          f"report version {report.version}." + (f" Reason: {reason}" if reason else ""))
    return check


# --------------------------------------------------------------------------- internal routes


@router.post("/assurance/projects/{project_id}/milestones", response_model=MilestoneDetailOut, status_code=201)
async def create_milestone(
    project_id: UUID,
    payload: MilestoneCreate,
    user: User = Depends(require_role(*rbac_matrix.write_roles("milestones"))),
    db: AsyncSession = Depends(get_db),
) -> MilestoneDetailOut:
    project = await _project_for(db, project_id, user)
    baseline = (await db.execute(select(func.max(RequirementBaseline.version)).where(
        RequirementBaseline.project_id == project.id, RequirementBaseline.status == "confirmed"))).scalar()
    m = Milestone(workspace_id=project.workspace_id, project_id=project.id, name=payload.name.strip(),
                  due_date=payload.due_date, contract_ref=(payload.contract_ref or "").strip() or None,
                  baseline_version=baseline, status="open", created_by_user_id=user.id)
    db.add(m)
    await db.flush()
    await _add_event(db, m, user, "created",
                     body=f"Scope: requirements baseline version {baseline}." if baseline else
                     "No confirmed requirements baseline yet; scope is the project's current requirements.")
    await _audit(db, user, m, "created", {"project": project.name, "baseline_version": baseline,
                                          "due_date": str(m.due_date) if m.due_date else None})
    await db.commit()
    await db.refresh(m)
    return await _detail(db, m, for_client=False)


@router.get("/assurance/projects/{project_id}/milestones", response_model=list[MilestoneOut])
async def list_milestones(project_id: UUID, user: User = Depends(get_internal_user),
                          db: AsyncSession = Depends(get_db)) -> list[MilestoneOut]:
    project = await _project_for(db, project_id, user)
    rows = (await db.execute(select(Milestone).where(Milestone.project_id == project.id)
                             .order_by(Milestone.created_at.desc()))).scalars().all()
    return [await _summary(db, m, project.name) for m in rows]


@router.get("/milestones/{milestone_id}", response_model=MilestoneDetailOut)
async def get_milestone(milestone_id: UUID, user: User = Depends(get_internal_user),
                        db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    return await _detail(db, await _milestone_for(db, milestone_id, user), for_client=False)


@router.post("/milestones/{milestone_id}/submissions", response_model=MilestoneDetailOut, status_code=201)
async def submit_delivery(milestone_id: UUID, payload: MilestoneSubmissionCreate,
                          user: User = Depends(get_internal_user),
                          db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    """Submit a delivery claim. The ref must resolve to exactly one ingested
    commit in the project's repository and is stored as the full SHA."""
    m = await _milestone_for(db, milestone_id, user, lock=True)
    if m.status not in SUBMITTABLE:
        raise HTTPException(status_code=409, detail=(
            "This milestone is already accepted." if m.status == "accepted"
            else "A submission is already waiting for a decision."))
    ref = payload.delivery_ref.strip().lower()
    if not _SHA.match(ref):
        raise HTTPException(status_code=422, detail="Give the delivery as a commit SHA (at least 7 hex characters), not a branch or tag name.")
    project = await db.get(AssuranceProject, m.project_id)
    assert project is not None
    shas = (await db.execute(select(Commit.sha).where(Commit.repo_id == project.repo_id, Commit.sha.startswith(ref))
                             .limit(2))).scalars().all()
    if not shas:
        raise HTTPException(status_code=422, detail="That commit hasn't been ingested for this project's repository yet.")
    if len(shas) > 1:
        raise HTTPException(status_code=422, detail="That short SHA matches more than one commit; give more characters.")
    version = ((await db.execute(select(func.max(MilestoneSubmission.version))
                                 .where(MilestoneSubmission.milestone_id == m.id))).scalar() or 0) + 1
    sub = MilestoneSubmission(milestone_id=m.id, version=version, delivery_ref=shas[0],
                              notes=payload.notes.strip() or None, submitted_by_user_id=user.id)
    db.add(sub)
    m.status = "submitted"
    await db.flush()
    await _add_event(db, m, user, "submitted", submission_id=sub.id,
                     body=f"Submission {version} at {shas[0][:12]}." + (f" {sub.notes}" if sub.notes else ""))
    await _audit(db, user, m, "submitted", {"version": version, "delivery_ref": shas[0]})
    await db.commit()
    await _run_check(db, m, sub, user, None)
    await db.commit()
    return await _detail(db, await _milestone_for(db, milestone_id, user), for_client=False)


@router.post("/milestones/{milestone_id}/decisions", response_model=MilestoneDetailOut, status_code=201)
async def record_decision(milestone_id: UUID, payload: MilestoneDecisionCreate,
                          user: User = Depends(require_role(*rbac_matrix.write_roles("milestone_decisions"))),
                          db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    m = await _milestone_for(db, milestone_id, user, lock=True)
    if m.status not in DECIDABLE:
        raise HTTPException(status_code=409, detail="There's no submission waiting for a decision.")
    sub = await _latest_submission(db, m.id)
    check = await _latest_check(db, sub.id) if sub else None
    if sub is None or check is None:
        raise HTTPException(status_code=409, detail="The submission hasn't been checked yet.")
    if sub.submitted_by_user_id == user.id:
        raise HTTPException(status_code=403, detail="You submitted this delivery, so someone else has to decide on it.")
    reason = payload.reason.strip()
    overridden = False
    if payload.decision == "accepted" and check.readiness in BLOCKING_READINESS:
        if not payload.override_blockers or len(reason) < MIN_OVERRIDE_REASON:
            raise HTTPException(status_code=409, detail=(
                f"The latest check is {BLOCKING_READINESS[check.readiness]}. To accept anyway, confirm the override "
                f"and give a reason of at least {MIN_OVERRIDE_REASON} characters."))
        overridden = True
    m.status = payload.decision
    await _add_event(db, m, user, "decision", decision=payload.decision, submission_id=sub.id, check_id=check.id,
                     body=reason + (f" (accepted despite {BLOCKING_READINESS[check.readiness]} readiness)"
                                    if overridden else ""))
    await _audit(db, user, m, "decision_recorded", {
        "decision": payload.decision, "reason": reason, "submission_version": sub.version,
        "delivery_ref": sub.delivery_ref, "check_attempt": check.attempt, "readiness": check.readiness,
        "overrode_blockers": overridden})
    await db.commit()
    return await _detail(db, await _milestone_for(db, milestone_id, user), for_client=False)


async def _comment(db: AsyncSession, m: Milestone, user: User, body: str) -> None:
    await _add_event(db, m, user, "comment", body=body.strip())
    await _audit(db, user, m, "comment_added", {"length": len(body.strip())})


async def _dispute(db: AsyncSession, m: Milestone, user: User, payload: MilestoneDisputeCreate) -> None:
    if m.status not in DISPUTABLE:
        raise HTTPException(status_code=409, detail="There's no submission or decision to dispute yet.")
    sub = await _latest_submission(db, m.id)
    previous = m.status
    m.status = "disputed"
    await _add_event(db, m, user, "dispute", body=payload.reason.strip(), submission_id=sub.id if sub else None)
    if payload.request_recheck:
        await _add_event(db, m, user, "recheck_requested", body="Recheck requested with the dispute.",
                         submission_id=sub.id if sub else None)
    await _audit(db, user, m, "disputed", {"previous_status": previous, "reason": payload.reason.strip(),
                                           "recheck_requested": payload.request_recheck})


@router.post("/milestones/{milestone_id}/comments", response_model=MilestoneDetailOut, status_code=201)
async def add_comment(milestone_id: UUID, payload: MilestoneCommentCreate, user: User = Depends(get_internal_user),
                      db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    m = await _milestone_for(db, milestone_id, user)
    await _comment(db, m, user, payload.body)
    await db.commit()
    return await _detail(db, m, for_client=False)


@router.post("/milestones/{milestone_id}/disputes", response_model=MilestoneDetailOut, status_code=201)
async def dispute_milestone(milestone_id: UUID, payload: MilestoneDisputeCreate,
                            user: User = Depends(get_internal_user),
                            db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    m = await _milestone_for(db, milestone_id, user, lock=True)
    await _dispute(db, m, user, payload)
    await db.commit()
    return await _detail(db, await _milestone_for(db, milestone_id, user), for_client=False)


@router.post("/milestones/{milestone_id}/recheck", response_model=MilestoneDetailOut, status_code=201)
async def recheck_milestone(milestone_id: UUID, payload: MilestoneRecheckCreate,
                            user: User = Depends(require_role(*rbac_matrix.write_roles("milestone_decisions"))),
                            db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    """A reviewer reruns verification on the latest submission (A15). The new
    result is a new check attempt and report version; nothing earlier changes.
    The milestone goes back to waiting for a decision."""
    m = await _milestone_for(db, milestone_id, user, lock=True)
    sub = await _latest_submission(db, m.id)
    if sub is None:
        raise HTTPException(status_code=409, detail="Nothing has been submitted yet.")
    previous = m.status
    check = await _run_check(db, m, sub, user, payload.reason.strip())
    m = await _milestone_for(db, milestone_id, user, lock=True)
    m.status = "submitted"
    await _audit(db, user, m, "rechecked", {"previous_status": previous, "reason": payload.reason.strip(),
                                            "submission_version": sub.version, "check_attempt": check.attempt,
                                            "readiness": check.readiness})
    await db.commit()
    return await _detail(db, await _milestone_for(db, milestone_id, user), for_client=False)


@router.post("/milestones/{milestone_id}/clients", response_model=MilestoneDetailOut, status_code=201)
async def grant_client_access(milestone_id: UUID, payload: MilestoneClientGrant,
                              user: User = Depends(require_role(*rbac_matrix.write_roles("client_portal"))),
                              db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    """Share one milestone with a client account in this workspace. Invite
    the person with the Client role first (Settings, Members)."""
    m = await _milestone_for(db, milestone_id, user)
    client = (await db.execute(select(User).where(User.workspace_id == m.workspace_id,
                                                  func.lower(User.email) == payload.email.strip().lower()))).scalar_one_or_none()
    if client is None or client.role != UserRole.CLIENT:
        raise HTTPException(status_code=422, detail="Invite this person with the Client role first, then share the milestone.")
    expires = datetime.now(UTC) + timedelta(days=payload.expires_in_days) if payload.expires_in_days else None
    grant = MilestoneClientAccess(milestone_id=m.id, user_id=client.id, granted_by_user_id=user.id, expires_at=expires)
    db.add(grant)
    await _add_event(db, m, user, "client_access_granted", body=f"Shared with {client.email}"
                     + (f" until {expires.date().isoformat()}." if expires else "."))
    await _audit(db, user, m, "client_access_granted", {"client": client.email,
                                                        "expires_at": expires.isoformat() if expires else None})
    await db.commit()
    return await _detail(db, m, for_client=False)


@router.delete("/milestones/{milestone_id}/clients/{access_id}", response_model=MilestoneDetailOut)
async def revoke_client_access(milestone_id: UUID, access_id: UUID,
                               user: User = Depends(require_role(*rbac_matrix.write_roles("client_portal"))),
                               db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    m = await _milestone_for(db, milestone_id, user)
    grant = await db.get(MilestoneClientAccess, access_id)
    if grant is None or grant.milestone_id != m.id:
        raise HTTPException(status_code=404, detail="Access grant not found")
    if grant.revoked_at is None:
        grant.revoked_at = datetime.now(UTC)
        client = await db.get(User, grant.user_id)
        await _add_event(db, m, user, "client_access_revoked", body=f"Access for {client.email if client else 'a client'} revoked.")
        await _audit(db, user, m, "client_access_revoked", {"client": client.email if client else None})
        await db.commit()
    return await _detail(db, m, for_client=False)


@router.get("/milestones/{milestone_id}/export")
async def export_milestone(milestone_id: UUID, user: User = Depends(get_internal_user),
                           db: AsyncSession = Depends(get_db)) -> dict:
    """Decision history for human approval and invoicing workflows. A record,
    not an instruction to pay."""
    detail = await _detail(db, await _milestone_for(db, milestone_id, user), for_client=False)
    return {"notice": "Record of human decisions on this milestone. VeriSprint does not approve payment.",
            "exported_at": datetime.now(UTC).isoformat(), "milestone": detail.model_dump(mode="json")}


# --------------------------------------------------------------------------- client routes


async def _client(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> User:
    if user.role != UserRole.CLIENT:
        raise HTTPException(status_code=403, detail="This area is for client accounts.")
    workspace = await db.get(Workspace, user.workspace_id) if user.workspace_id else None
    if workspace is None or not workspace_has_active_access(workspace):
        raise HTTPException(status_code=402, detail="This workspace's subscription isn't active.")
    return user


@client_router.get("", response_model=list[MilestoneOut])
async def client_list_milestones(user: User = Depends(_client), db: AsyncSession = Depends(get_db)) -> list[MilestoneOut]:
    now = datetime.now(UTC)
    grants = (await db.execute(select(MilestoneClientAccess).where(MilestoneClientAccess.user_id == user.id))).scalars().all()
    ids = sorted({g.milestone_id for g in grants if _grant_active(g, now)}, key=str)
    out = []
    for mid in ids:
        m = await db.get(Milestone, mid)
        if m is not None and m.workspace_id == user.workspace_id:
            project = await db.get(AssuranceProject, m.project_id)
            out.append(await _summary(db, m, project.name if project else ""))
    return out


@client_router.get("/{milestone_id}", response_model=MilestoneDetailOut)
async def client_get_milestone(milestone_id: UUID, user: User = Depends(_client),
                               db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    return await _detail(db, await _milestone_for_client(db, milestone_id, user), for_client=True)


@client_router.get("/{milestone_id}/checks/{check_id}/pdf")
async def client_check_pdf(milestone_id: UUID, check_id: UUID, user: User = Depends(_client),
                           db: AsyncSession = Depends(get_db)) -> Response:
    """The check's report version as a PDF, with code locations removed."""
    m = await _milestone_for_client(db, milestone_id, user)
    row = (await db.execute(select(MilestoneCheck, ReportDocument)
                            .join(MilestoneSubmission, MilestoneSubmission.id == MilestoneCheck.submission_id)
                            .join(ReportDocument, ReportDocument.id == MilestoneCheck.report_id)
                            .where(MilestoneCheck.id == check_id, MilestoneSubmission.milestone_id == m.id))).first()
    if row is None or row[1].snapshot_json is None:
        raise HTTPException(status_code=404, detail="Report not found")
    report = row[1]
    body = render_pdf(redact(report.snapshot_json or {}, "summary"), report_meta(report))
    return Response(content=body, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="milestone-report-v{report.version}.pdf"'})


@client_router.post("/{milestone_id}/comments", response_model=MilestoneDetailOut, status_code=201)
async def client_comment(milestone_id: UUID, payload: MilestoneCommentCreate, user: User = Depends(_client),
                         db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    m = await _milestone_for_client(db, milestone_id, user)
    await _comment(db, m, user, payload.body)
    await db.commit()
    return await _detail(db, m, for_client=True)


@client_router.post("/{milestone_id}/disputes", response_model=MilestoneDetailOut, status_code=201)
async def client_dispute(milestone_id: UUID, payload: MilestoneDisputeCreate, user: User = Depends(_client),
                         db: AsyncSession = Depends(get_db)) -> MilestoneDetailOut:
    """A client disputes and may ask for a recheck; a reviewer decides whether to run it."""
    m = await _milestone_for_client(db, milestone_id, user)
    m = (await db.execute(select(Milestone).where(Milestone.id == m.id).with_for_update())).scalar_one()
    await _dispute(db, m, user, payload)
    await db.commit()
    return await _detail(db, await _milestone_for_client(db, milestone_id, user), for_client=True)
