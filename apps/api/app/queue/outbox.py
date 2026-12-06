"""
Transactional outbox for arq background jobs.

Writers call `queue_job(db, job_name, *args, **kwargs)` inside their active DB
transaction, commit first, and then call `flush_outbox_events(db, events)`.
Because the outbox rows are committed atomically with the domain rows, workers
never wake up before the commit lands, and a transient Redis failure leaves
`status="pending"` rows for `sweep_pending_outbox` to retry.
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import OutboxEvent
from app.db.session import AsyncSessionLocal
from app.queue.client import enqueue

logger = logging.getLogger(__name__)


def queue_job(db: AsyncSession, job_name: str, *args, **kwargs) -> OutboxEvent:
    """Record a pending background job in the current uncommitted DB transaction."""
    event = OutboxEvent(
        job_name=job_name,
        payload_json={"args": list(args), "kwargs": kwargs},
        status="pending",
    )
    db.add(event)
    return event


async def flush_outbox_events(db: AsyncSession, events: list[OutboxEvent]) -> None:
    """Dispatch `events` to Redis/arq AFTER the caller's transaction has committed."""
    if not events:
        return

    now = datetime.now(timezone.utc)
    for event in events:
        if event.status == "dispatched":
            continue
        payload = event.payload_json or {}
        args = payload.get("args") or []
        kwargs = payload.get("kwargs") or {}
        event.attempts += 1
        try:
            await enqueue(event.job_name, *args, **kwargs)
            event.status = "dispatched"
            event.dispatched_at = now
            event.last_error = None
        except Exception as exc:
            logger.warning("Failed to dispatch outbox event %s (%s): %s", event.id, event.job_name, exc)
            event.last_error = str(exc)

    await db.commit()


async def sweep_pending_outbox(ctx=None, *, limit: int = 100) -> int:
    """arq cron / maintenance job: retry any pending outbox rows that missed immediate dispatch."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(OutboxEvent)
            .where(OutboxEvent.status == "pending")
            .order_by(OutboxEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        events = list(result.scalars().all())
        if not events:
            return 0
        await flush_outbox_events(db, events)
        return sum(1 for e in events if e.status == "dispatched")
