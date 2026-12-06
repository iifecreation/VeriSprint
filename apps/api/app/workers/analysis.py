"""
LLM analysis worker job (Step 3): pulls a commit or PR snapshot's raw diff,
asks Claude for a plain-English summary + EvidenceItems, persists them, and — if
linked to a ticket — kicks off confidence scoring and reconciliation via the
transactional outbox.
"""
import asyncio
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.evidence_queries import compute_evidence_hash
from app.db.models import Commit, EvidenceItem, PullRequestSnapshot, Ticket
from app.db.session import AsyncSessionLocal
from app.integrations.llm_client import analyze_commit_diff, embed_text
from app.integrations.object_storage import get_raw_diff
from app.queue.outbox import flush_outbox_events, queue_job


async def _record_diff_analysis(
    db: AsyncSession,
    *,
    repo_id: UUID,
    message: str,
    raw_diff_object_key: str,
    existing_ticket_key: str | None,
    target: Commit | PullRequestSnapshot,
    commit_id: UUID | None = None,
    pull_request_snapshot_id: UUID | None = None,
) -> None:
    diff = await asyncio.to_thread(get_raw_diff, raw_diff_object_key)
    try:
        result = await asyncio.to_thread(analyze_commit_diff, message, diff)
    except Exception:
        target.status = "failed"
        await db.commit()
        raise

    ticket_key = existing_ticket_key or result.get("ticket_key")
    if ticket_key and not target.linked_ticket_key:
        target.linked_ticket_key = ticket_key

    items_to_add = [
        EvidenceItem(
            commit_id=commit_id,
            pull_request_snapshot_id=pull_request_snapshot_id,
            ticket_key=ticket_key,
            kind="summary",
            description=result["summary"],
            metadata_json={
                "integrity_sha256": compute_evidence_hash(
                    commit_id=commit_id,
                    pull_request_snapshot_id=pull_request_snapshot_id,
                    ticket_key=ticket_key,
                    kind="summary",
                    description=result["summary"],
                    file_path=None,
                    line_range=None,
                )
            },
        )
    ]
    for item in result.get("evidence_items", []):
        items_to_add.append(
            EvidenceItem(
                commit_id=commit_id,
                pull_request_snapshot_id=pull_request_snapshot_id,
                ticket_key=ticket_key,
                kind=item["kind"],
                description=item["description"],
                file_path=item.get("file_path"),
                line_range=item.get("line_range"),
                metadata_json={
                    "integrity_sha256": compute_evidence_hash(
                        commit_id=commit_id,
                        pull_request_snapshot_id=pull_request_snapshot_id,
                        ticket_key=ticket_key,
                        kind=item["kind"],
                        description=item["description"],
                        file_path=item.get("file_path"),
                        line_range=item.get("line_range"),
                    )
                },
            )
        )

    for ev in items_to_add:
        vec = await asyncio.to_thread(embed_text, f"[{ev.kind}] {ev.description}")
        if vec is not None:
            ev.embedding = vec
        db.add(ev)

    target.status = "analyzed"
    outbox_events = []
    if ticket_key:
        ticket_result = await db.execute(
            select(Ticket).where(Ticket.repo_id == repo_id, Ticket.key == ticket_key)
        )
        ticket = ticket_result.scalar_one_or_none()
        if ticket is not None:
            outbox_events.append(queue_job(db, "compute_confidence", str(ticket.id)))
            outbox_events.append(queue_job(db, "reconcile_ticket", str(ticket.id)))

    await db.commit()
    await flush_outbox_events(db, outbox_events)


async def analyze_commit(ctx, commit_id: str) -> None:
    async with AsyncSessionLocal() as db:
        commit = await db.get(Commit, UUID(commit_id))
        if commit is None:
            return
        await _record_diff_analysis(
            db,
            repo_id=commit.repo_id,
            message=commit.message,
            raw_diff_object_key=commit.raw_diff_object_key,
            existing_ticket_key=commit.linked_ticket_key,
            target=commit,
            commit_id=commit.id,
        )


async def analyze_pull_request_snapshot(ctx, snapshot_id: str) -> None:
    async with AsyncSessionLocal() as db:
        snapshot = await db.get(PullRequestSnapshot, UUID(snapshot_id))
        if snapshot is None:
            return
        message = f"{snapshot.title}\n\n{snapshot.body or ''}"
        await _record_diff_analysis(
            db,
            repo_id=snapshot.repo_id,
            message=message,
            raw_diff_object_key=snapshot.raw_diff_object_key,
            existing_ticket_key=snapshot.linked_ticket_key,
            target=snapshot,
            pull_request_snapshot_id=snapshot.id,
        )
