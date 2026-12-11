"""
Calibration (VeriSprint 2.0): per month, across the whole repository, how
often claimed progress held up against verified evidence. Used to calibrate
planning and the engine itself.

Workspace-level by design. This was a per-person, per-month table; the 2.0
requirements rule out ranking individuals, so no row, field or filter here
names a person.

Definition: a month's tickets are every ticket in the repo that had at least
one ConfidenceScore computed during that month. A ticket counts as
"supported" when its most recent score is at or above the overview's
supported cut (app/delivery_overview.SUPPORTED_MIN) and it has no open
delivery flag. The same rules as the Overview page, so the two never disagree.
The latest score is today's, not the score as it stood that month.
"""
from collections import defaultdict
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_repo_for_user
from app.billing_access import require_active_access
from app.db.models import ConfidenceScore, ReconciliationFlag, Repo, Ticket
from app.db.session import get_db
from app.delivery_overview import DELIVERY_FLAG_TYPES, SUPPORTED_MIN
from app.schemas import CalibrationMonth

router = APIRouter(prefix="/accuracy", tags=["accuracy"], dependencies=[Depends(require_active_access)])


@router.get("", response_model=list[CalibrationMonth])
async def get_calibration(repo: Repo = Depends(get_repo_for_user), db: AsyncSession = Depends(get_db)) -> list[CalibrationMonth]:
    scores = (
        await db.execute(
            select(ConfidenceScore)
            .join(Ticket, ConfidenceScore.ticket_id == Ticket.id)
            .where(Ticket.repo_id == repo.id)
            .order_by(ConfidenceScore.computed_at)
        )
    ).scalars().all()
    if not scores:
        return []

    months: dict[str, set[UUID]] = defaultdict(set)
    latest: dict[UUID, int] = {}
    for s in scores:  # ascending, so the last write per ticket is its latest score
        months[s.computed_at.strftime("%Y-%m")].add(s.ticket_id)
        latest[s.ticket_id] = s.score

    flagged = {
        tid
        for (tid,) in (
            await db.execute(
                select(ReconciliationFlag.ticket_id).where(
                    ReconciliationFlag.ticket_id.in_(latest),
                    ReconciliationFlag.is_resolved.is_(False),
                    ReconciliationFlag.flag_type.in_(DELIVERY_FLAG_TYPES),
                )
            )
        ).all()
        if tid is not None
    }

    out = []
    for month in sorted(months):
        ids = months[month]
        supported = sum(1 for t in ids if latest[t] >= SUPPORTED_MIN and t not in flagged)
        out.append(
            CalibrationMonth(
                month=month,
                tickets_checked=len(ids),
                tickets_supported=supported,
                tickets_with_open_flags=sum(1 for t in ids if t in flagged),
                avg_confidence_score=round(sum(latest[t] for t in ids) / len(ids), 1),
                supported_pct=round(100 * supported / len(ids), 1),
            )
        )
    return out
