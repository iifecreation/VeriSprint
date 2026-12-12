"""Continuous-assurance bookkeeping (Phase 5, VS-06, A10, A11, A20).

- Finding lifecycle: each finding fingerprint is open, resolved (a run no
  longer finds it) or reopened (it came back, with the new evidence).
- Alert ledger: alert items are unique by key, so the same finding episode or
  the same revision's regression is never alerted twice.
- Usage ledger: one row per logical run, unique by idempotency key, written in
  the same transaction as the run's results. A duplicate webhook or a worker
  restart finds the row and does nothing, so there's one run and one charge.
"""
from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AssuranceAlert, AssuranceFinding, FindingHistory, UsageLedgerEntry


def finding_key(severity: str, category: str, file_path: str | None, title: str) -> str:
    return hashlib.sha256(f"{severity}:{category}:{file_path or '*'}:{title}".encode()).hexdigest()


@dataclass
class LifecycleChanges:
    opened: list[FindingHistory] = field(default_factory=list)
    reopened: list[FindingHistory] = field(default_factory=list)
    resolved: list[FindingHistory] = field(default_factory=list)

    def alert_items(self, revision: str | None) -> list[tuple[str, str, str]]:
        """(dedupe_key, kind, detail). Keyed by finding and episode, not revision:
        a finding that stays open across many pushes alerts once."""
        items = []
        for h in self.opened:
            items.append((f"{h.project_id}:finding:{h.fingerprint}:0", "finding_opened",
                          f"New {h.severity} finding: {h.title}" + (f" ({h.file_path})" if h.file_path else "")))
        for h in self.reopened:
            items.append((f"{h.project_id}:finding:{h.fingerprint}:{h.reopened_count}", "finding_reopened",
                          f"Reopened {h.severity} finding: {h.title}" + (f" ({h.file_path})" if h.file_path else "")
                          + (f", new evidence {h.last_evidence_ref}" if h.last_evidence_ref else "")))
        return items


async def reconcile_findings(db: AsyncSession, project_id: UUID, current: Sequence[AssuranceFinding],
                             revision: str | None) -> LifecycleChanges:
    """Bring finding_history in line with the findings a run just produced."""
    now = datetime.now(UTC)
    history = {h.fingerprint: h for h in (await db.execute(
        select(FindingHistory).where(FindingHistory.project_id == project_id).with_for_update())).scalars()}
    changes = LifecycleChanges()
    seen: set[str] = set()
    for f in current:
        fp = finding_key(f.severity, f.category, f.file_path, f.title)
        if fp in seen:
            continue
        seen.add(fp)
        h = history.get(fp)
        if h is None:
            h = FindingHistory(project_id=project_id, fingerprint=fp, severity=f.severity, category=f.category,
                               title=f.title[:255], file_path=f.file_path, state="open", first_seen_at=now,
                               last_seen_at=now, reopened_count=0, last_evidence_ref=f.evidence_ref,
                               last_revision=revision)
            db.add(h)
            changes.opened.append(h)
            continue
        if h.state == "resolved":
            h.state = "open"
            h.resolved_at = None
            h.reopened_count = (h.reopened_count or 0) + 1
            changes.reopened.append(h)
        h.last_seen_at = now
        h.last_evidence_ref = f.evidence_ref
        h.last_revision = revision
    for fp, h in history.items():
        if fp not in seen and h.state == "open":
            h.state = "resolved"
            h.resolved_at = now
            changes.resolved.append(h)
    await db.flush()
    return changes


async def record_alerts(db: AsyncSession, project_id: UUID, items: Iterable[tuple[str, str, str]],
                        revision: str | None) -> list[AssuranceAlert]:
    """Insert alert items; return only the ones not alerted before."""
    fresh: list[AssuranceAlert] = []
    for key, kind, detail in items:
        row_id = (await db.execute(
            pg_insert(AssuranceAlert)
            .values(project_id=project_id, dedupe_key=key[:160], kind=kind, detail=detail, revision=revision)
            .on_conflict_do_nothing(index_elements=["dedupe_key"])
            .returning(AssuranceAlert.id))).scalar()
        if row_id is not None:
            alert = await db.get(AssuranceAlert, row_id)
            assert alert is not None
            fresh.append(alert)
    return fresh


async def claim_run(db: AsyncSession, *, workspace_id: UUID, key: str, kind: str, project_id: UUID | None = None,
                    revision: str | None = None, cost_usd: float = 0.0) -> bool:
    """Record the charge for a logical run. False if that run already happened
    (or is happening in another transaction, which this waits for)."""
    row_id = (await db.execute(
        pg_insert(UsageLedgerEntry)
        .values(workspace_id=workspace_id, idempotency_key=key[:200], kind=kind, project_id=project_id,
                revision=revision, units=1, cost_usd=cost_usd)
        .on_conflict_do_nothing(index_elements=["idempotency_key"])
        .returning(UsageLedgerEntry.id))).scalar()
    return row_id is not None
