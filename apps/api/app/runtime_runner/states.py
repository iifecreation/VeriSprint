"""Runtime job state machine (ADR-0009).

Every state change goes through `transition`, which refuses illegal moves and
appends a row to the append-only `runtime_job_events` log in the caller's
transaction.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RuntimeJob, RuntimeJobEvent

QUEUED = "queued"
DISPATCHED = "dispatched"
RUNNING = "running"
CANCELLING = "cancelling"
COMPLETED = "completed"
FAILED = "failed"
TIMED_OUT = "timed_out"
CANCELLED = "cancelled"

STATES = (QUEUED, DISPATCHED, RUNNING, CANCELLING, COMPLETED, FAILED, TIMED_OUT, CANCELLED)
TERMINAL = frozenset({COMPLETED, FAILED, TIMED_OUT, CANCELLED})
ACTIVE = frozenset({DISPATCHED, RUNNING, CANCELLING})  # the runner fleet may hold resources

TRANSITIONS: dict[str, frozenset[str]] = {
    QUEUED: frozenset({DISPATCHED, CANCELLED, FAILED}),
    DISPATCHED: frozenset({RUNNING, CANCELLING, COMPLETED, FAILED, TIMED_OUT}),
    RUNNING: frozenset({CANCELLING, COMPLETED, FAILED, TIMED_OUT}),
    CANCELLING: frozenset({CANCELLED, FAILED, TIMED_OUT}),
    COMPLETED: frozenset(),
    FAILED: frozenset(),
    TIMED_OUT: frozenset(),
    CANCELLED: frozenset(),
}

TARGET_KINDS = ("tests", "http", "browser")
CLEANUP_STATUSES = ("pending", "confirmed", "failed", "not_needed")


class IllegalTransition(Exception):
    def __init__(self, from_state: str, to_state: str):
        super().__init__(f"Runtime job cannot move from {from_state} to {to_state}.")
        self.from_state = from_state
        self.to_state = to_state


def can_transition(from_state: str, to_state: str) -> bool:
    return to_state in TRANSITIONS.get(from_state, frozenset())


def _now() -> datetime:
    return datetime.now(UTC)


def log_event(db: AsyncSession, job: RuntimeJob, *, actor: str, event: str, detail: dict[str, Any] | None = None,
              from_state: str | None = None, to_state: str | None = None) -> RuntimeJobEvent:
    row = RuntimeJobEvent(job_id=job.id, workspace_id=job.workspace_id, actor=actor[:64], event=event[:64],
                          from_state=from_state, to_state=to_state, detail_json=detail or {})
    db.add(row)
    return row


def transition(db: AsyncSession, job: RuntimeJob, to_state: str, *, actor: str, reason: str | None = None,
               detail: dict[str, Any] | None = None, now: datetime | None = None) -> None:
    """Move `job` to `to_state` or raise IllegalTransition. Caller commits."""
    from_state = job.state
    if not can_transition(from_state, to_state):
        raise IllegalTransition(from_state, to_state)
    at = now or _now()
    job.state = to_state
    if to_state == DISPATCHED:
        job.dispatched_at = at
    elif to_state == RUNNING:
        job.started_at = at
    if to_state in TERMINAL:
        job.finished_at = at
        if to_state != COMPLETED and reason:
            job.failure_reason = reason[:2000]
    info = dict(detail or {})
    if reason:
        info["reason"] = reason[:2000]
    log_event(db, job, actor=actor, event="state_changed", detail=info, from_state=from_state, to_state=to_state)
