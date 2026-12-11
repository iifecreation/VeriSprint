"""
Ticket sync + reconciliation (Step 5).

MVP: tickets can be created manually (for the demo) or synced from Jira/Linear
via `app/integrations/jira_client.py`. `POST /tickets/{id}/reconcile` re-runs
the reconciliation engine on demand; normally it's triggered by the worker
after new commits land (see `app/workers/reconciliation.py`).
"""
from collections import defaultdict
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.public_errors import unavailable
from app.audit import record_audit_for_user
from app.auth import rbac_matrix
from app.auth.dependencies import ensure_workspace_access, get_internal_user, get_repo_for_user, require_role
from app.db.evidence_queries import select_evidence_for_ticket
from app.db.models import ConfidenceScore, EvidenceItem, Repo, ReconciliationFlag, Ticket, TicketStatusChange, User
from app.db.session import get_db
from app.queue.client import enqueue
from app.schemas import (
    ImpactMapEntry,
    TicketCreate,
    TicketOut,
    TicketSyncRequest,
    TicketSyncResult,
    TicketUpdate,
)
from app.billing_access import require_active_access
from app.workers.ticket_sync import sync_repo_tickets

router = APIRouter(prefix="/tickets", tags=["tickets"], dependencies=[Depends(require_active_access)])


async def _ticket_for_user(
    ticket_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> Ticket:
    ticket = await db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    repo = await db.get(Repo, ticket.repo_id)
    if repo is not None:
        ensure_workspace_access(user, repo.workspace_id)
    return ticket


@router.get("", response_model=list[TicketOut])
async def list_tickets(repo: Repo = Depends(get_repo_for_user), db: AsyncSession = Depends(get_db)) -> list[dict]:
    result = await db.execute(select(Ticket).where(Ticket.repo_id == repo.id).order_by(Ticket.key).limit(1000))
    tickets = list(result.scalars().all())
    return await _tickets_to_out(db, tickets)


@router.get("/{ticket_id}", response_model=TicketOut)
async def get_ticket(ticket: Ticket = Depends(_ticket_for_user), db: AsyncSession = Depends(get_db)) -> dict:
    return await _to_ticket_out(db, ticket)


@router.post("", response_model=TicketOut)
async def create_ticket(
    payload: TicketCreate,
    user: User = Depends(require_role(*rbac_matrix.write_roles("tickets"))),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = await db.get(Repo, payload.repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")
    ensure_workspace_access(user, repo.workspace_id)

    ticket = Ticket(**payload.model_dump())
    db.add(ticket)
    await db.flush()
    await record_audit_for_user(
        db, user=user, action="ticket.created", entity_type="ticket", entity_id=str(ticket.id),
        repo_id=ticket.repo_id, after={"key": ticket.key, "status": ticket.status},
    )
    await db.commit()
    # Commits for this key may already be analysed (ticket created after the
    # work, or imported from Jira later) — score it now instead of waiting
    # for the next commit that mentions it.
    await enqueue("compute_confidence", str(ticket.id))
    await enqueue("reconcile_ticket", str(ticket.id))
    await db.refresh(ticket)
    return await _to_ticket_out(db, ticket)


@router.post("/sync", response_model=TicketSyncResult)
async def sync_tickets(
    payload: TicketSyncRequest,
    user: User = Depends(require_role(*rbac_matrix.write_roles("tickets"))),
    db: AsyncSession = Depends(get_db),
) -> TicketSyncResult:
    repo = await db.get(Repo, payload.repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")
    ensure_workspace_access(user, repo.workspace_id)
    try:
        counts = await sync_repo_tickets(
            db,
            repo_id=repo.id,
            provider=payload.provider,
            project_key=payload.project_key,
            actor=user.email or user.github_login or str(user.id),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise unavailable(f"Ticket sync with {payload.provider.title()}", exc) from exc
    return TicketSyncResult(provider=payload.provider, **counts)


@router.patch("/{ticket_id}", response_model=TicketOut)
async def update_ticket(
    payload: TicketUpdate,
    ticket: Ticket = Depends(_ticket_for_user),
    user: User = Depends(require_role(*rbac_matrix.write_roles("tickets"))),
    db: AsyncSession = Depends(get_db),
) -> dict:
    before = {
        "status": ticket.status,
        "title": ticket.title,
        "acceptance_criteria": ticket.acceptance_criteria,
        "assignee_github_login": ticket.assignee_github_login,
    }
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(ticket, field, value)

    # Value Stream View (Phase 3 competitor-parity) reads time-in-stage from
    # this log — only written on a genuine status change, never backfilled.
    if "status" in updates and updates["status"] != before["status"]:
        db.add(TicketStatusChange(ticket_id=ticket.id, from_status=before["status"], to_status=updates["status"]))

    await db.flush()

    await record_audit_for_user(
        db, user=user, action="ticket.updated", entity_type="ticket", entity_id=str(ticket.id),
        repo_id=ticket.repo_id, before=before, after=updates,
    )
    await db.commit()

    # A status or acceptance-criteria change can change the claimed-vs-shipped
    # picture — re-run reconciliation, and re-check for drift if the criteria changed.
    if "status" in updates:
        # The confidence score reads the ticket's status too.
        await enqueue("compute_confidence", str(ticket.id))
        await enqueue("reconcile_ticket", str(ticket.id))
    if "acceptance_criteria" in updates:
        await enqueue("detect_ticket_drift", str(ticket.id))

    await db.refresh(ticket)
    return await _to_ticket_out(db, ticket)


@router.post("/{ticket_id}/reconcile")
async def reconcile_ticket(ticket: Ticket = Depends(_ticket_for_user)) -> dict:
    await enqueue("reconcile_ticket", str(ticket.id))
    return {"queued": True}


@router.post("/{ticket_id}/detect-drift")
async def trigger_drift_detection(ticket: Ticket = Depends(_ticket_for_user)) -> dict:
    if not ticket.acceptance_criteria:
        raise HTTPException(status_code=400, detail="Ticket has no acceptance_criteria to compare against")
    await enqueue("detect_ticket_drift", str(ticket.id))
    return {"queued": True}


@router.get("/{ticket_id}/impact-map", response_model=list[ImpactMapEntry])
async def get_impact_map(
    ticket: Ticket = Depends(_ticket_for_user), db: AsyncSession = Depends(get_db)
) -> list[ImpactMapEntry]:
    """
    Cross-file impact map (spec Phase 2): which real files a ticket's shipped
    evidence touches — a simple, honest aggregation of EvidenceItem.file_path,
    not a guessed dependency graph.
    """
    # Tenancy: ticket keys are unique only per repo, so a bare ticket_key
    # lookup would fold another workspace's same-key evidence into this
    # ticket's impact map. Scope through the owning commit or PR snapshot's repo.
    result = await db.execute(
        select_evidence_for_ticket(ticket.repo_id, ticket.key).where(EvidenceItem.file_path.is_not(None))
    )
    by_file: dict[str, list[str]] = defaultdict(list)
    for item in result.scalars().all():
        by_file[item.file_path].append(item.kind.value)

    entries = [
        ImpactMapEntry(file_path=path, evidence_count=len(kinds), kinds=sorted(set(kinds)))
        for path, kinds in by_file.items()
    ]
    entries.sort(key=lambda e: e.evidence_count, reverse=True)
    return entries


async def _tickets_to_out(db: AsyncSession, tickets: list[Ticket]) -> list[dict]:
    """Batch-load latest confidence score + open flags in 2 queries (not 2N)."""
    if not tickets:
        return []
    ticket_ids = [t.id for t in tickets]
    scores_result = await db.execute(
        select(ConfidenceScore)
        .where(ConfidenceScore.ticket_id.in_(ticket_ids))
        .order_by(ConfidenceScore.ticket_id, ConfidenceScore.computed_at.desc())
        .distinct(ConfidenceScore.ticket_id)
    )
    latest_scores = {s.ticket_id: s for s in scores_result.scalars().all()}

    flags_result = await db.execute(
        select(ReconciliationFlag).where(
            ReconciliationFlag.ticket_id.in_(ticket_ids),
            ReconciliationFlag.is_resolved.is_(False),
        )
    )
    flags_by_ticket: dict[UUID, list[ReconciliationFlag]] = defaultdict(list)
    for flag in flags_result.scalars().all():
        if flag.ticket_id is not None:
            flags_by_ticket[flag.ticket_id].append(flag)

    return [
        {
            "id": t.id,
            "key": t.key,
            "title": t.title,
            "status": t.status,
            "assignee_github_login": t.assignee_github_login,
            "confidence": latest_scores.get(t.id),
            "flags": flags_by_ticket.get(t.id, []),
        }
        for t in tickets
    ]


async def _to_ticket_out(db: AsyncSession, ticket: Ticket) -> dict:
    return (await _tickets_to_out(db, [ticket]))[0]
