"""PR checks tied to a head SHA (Phase 5, VS-04, A10).

A check run records the PR number and head SHA it verified. When the PR gets
a new head (a new check, or a `pull_request` synchronize webhook), every
earlier current run for that PR becomes stale and names the newer SHA, so an
old "passed" can never stand for code it didn't see.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import PrCheckRun


async def mark_superseded(db: AsyncSession, repo_id: UUID, pr_number: int, head_sha: str, reason: str) -> int:
    """Mark current runs for this PR on any other head as stale. Returns how many."""
    res = await db.execute(
        update(PrCheckRun)
        .where(PrCheckRun.repo_id == repo_id, PrCheckRun.pr_number == pr_number,
               PrCheckRun.status == "current", PrCheckRun.head_sha != head_sha)
        .values(status="stale", superseded_by_sha=head_sha, stale_reason=reason[:255])
    )
    return int(getattr(res, "rowcount", 0) or 0)


async def find_run(db: AsyncSession, repo_id: UUID, pr_number: int, head_sha: str, input_hash: str) -> PrCheckRun | None:
    return (await db.execute(select(PrCheckRun).where(
        PrCheckRun.repo_id == repo_id, PrCheckRun.pr_number == pr_number, PrCheckRun.head_sha == head_sha,
        PrCheckRun.input_hash == input_hash).order_by(PrCheckRun.created_at.desc()).limit(1))).scalar_one_or_none()


def publish_state() -> tuple[str, str]:
    """GitHub check runs need a GitHub App installation to publish and to test
    against. Neither exists here, so results are recorded and never claimed
    as published."""
    s = get_settings()
    if not (s.github_app_id and s.github_app_private_key):
        return "not_published", "GitHub App credentials aren't configured on this server; the result is recorded in VeriSprint only."
    return "not_published", "Publishing GitHub check runs isn't enabled yet: it hasn't been tested against a real GitHub App installation."
