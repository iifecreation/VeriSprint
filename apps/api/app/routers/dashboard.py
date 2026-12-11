"""
PM dashboard + Developer view (Step 7), enriched with real 30-day Git & PR
delivery signals so the workspace cockpit surfaces Commit Velocity, Open/Merged PRs,
Orphan Commits, Active Contributors, and Cycle Time directly alongside ticket evidence.
"""
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_repo_for_user
from app.billing_access import require_active_access
from app.db.models import Commit, ConfidenceScore, PullRequest, ReconciliationFlag, Repo, Ticket
from app.db.session import get_db
from app.delivery_overview import build_overview
from app.metrics import compute_efficiency_metrics
from app.schemas import DeliveryOverviewOut

router = APIRouter(prefix="/dashboard", tags=["dashboard"], dependencies=[Depends(require_active_access)])


@router.get("/overview", response_model=DeliveryOverviewOut)
async def delivery_overview(repo: Repo = Depends(get_repo_for_user), db: AsyncSession = Depends(get_db)) -> DeliveryOverviewOut:
    """Delivery risk and verification overview for one repository (see app/delivery_overview.py)."""
    o = await build_overview(db, repo.id)
    return DeliveryOverviewOut.model_validate(o, from_attributes=True)


@router.get("/summary")
async def dashboard_summary(repo: Repo = Depends(get_repo_for_user), db: AsyncSession = Depends(get_db)) -> dict:
    now = datetime.now(UTC)
    cutoff_30d = now - timedelta(days=30)

    ticket_count = await db.scalar(
        select(func.count()).select_from(Ticket).where(Ticket.repo_id == repo.id)
    )
    avg_confidence = await db.scalar(
        select(func.avg(ConfidenceScore.score))
        .join(Ticket, Ticket.id == ConfidenceScore.ticket_id)
        .where(Ticket.repo_id == repo.id)
    )
    open_flags = await db.scalar(
        select(func.count())
        .select_from(ReconciliationFlag)
        .join(Ticket, Ticket.id == ReconciliationFlag.ticket_id)
        .where(Ticket.repo_id == repo.id, ReconciliationFlag.is_resolved.is_(False))
    )

    commits_30d = await db.scalar(
        select(func.count())
        .select_from(Commit)
        .where(Commit.repo_id == repo.id, Commit.committed_at >= cutoff_30d)
    )
    orphan_commits = await db.scalar(
        select(func.count())
        .select_from(Commit)
        .where(Commit.repo_id == repo.id, Commit.linked_ticket_key.is_(None))
    )
    open_prs = await db.scalar(
        select(func.count())
        .select_from(PullRequest)
        .where(PullRequest.repo_id == repo.id, PullRequest.state == "open")
    )
    merged_prs_30d = await db.scalar(
        select(func.count())
        .select_from(PullRequest)
        .where(
            PullRequest.repo_id == repo.id,
            PullRequest.state == "merged",
            PullRequest.merged_at.is_not(None),
            PullRequest.merged_at >= cutoff_30d,
        )
    )
    active_contributors_30d = await db.scalar(
        select(func.count(func.distinct(Commit.author_github_login)))
        .where(Commit.repo_id == repo.id, Commit.committed_at >= cutoff_30d)
    )
    last_commit_at = await db.scalar(
        select(func.max(Commit.committed_at)).where(Commit.repo_id == repo.id)
    )
    efficiency = await compute_efficiency_metrics(db, [repo.id], cutoff_30d, now)

    start_14d = datetime.combine((now - timedelta(days=13)).date(), datetime.min.time(), tzinfo=UTC)
    commit_rows = (
        await db.execute(
            select(Commit.committed_at).where(Commit.repo_id == repo.id, Commit.committed_at >= start_14d)
        )
    ).scalars().all()
    pr_rows = (
        await db.execute(
            select(PullRequest.merged_at).where(
                PullRequest.repo_id == repo.id,
                PullRequest.state == "merged",
                PullRequest.merged_at.is_not(None),
                PullRequest.merged_at >= start_14d,
            )
        )
    ).scalars().all()

    commits_by_day: dict[str, int] = defaultdict(int)
    for ts in commit_rows:
        commits_by_day[ts.astimezone(UTC).date().isoformat()] += 1

    prs_by_day: dict[str, int] = defaultdict(int)
    for pr_ts in pr_rows:
        if pr_ts is not None:
            prs_by_day[pr_ts.astimezone(UTC).date().isoformat()] += 1

    daily_activity = []
    for offset in range(13, -1, -1):
        day_str = (now - timedelta(days=offset)).astimezone(UTC).date().isoformat()
        daily_activity.append({
            "date": day_str,
            "commits": commits_by_day[day_str],
            "merged_prs": prs_by_day[day_str],
        })

    return {
        "ticket_count": ticket_count or 0,
        "avg_confidence": round(avg_confidence, 1) if avg_confidence is not None else None,
        "open_flags": open_flags or 0,
        "commits_30d": commits_30d or 0,
        "orphan_commits": orphan_commits or 0,
        "open_prs": open_prs or 0,
        "merged_prs_30d": merged_prs_30d or 0,
        "active_contributors_30d": active_contributors_30d or 0,
        "avg_cycle_time_hours": efficiency.cycle_time_hours,
        "last_commit_at": last_commit_at.isoformat() if last_commit_at else None,
        "daily_activity": daily_activity,
    }
