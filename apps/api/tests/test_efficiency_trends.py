"""Tests for weekly time-series buckets in compute_efficiency_metrics."""
from datetime import datetime, timedelta, timezone

from app.db.models import Commit, PullRequest
from app.metrics import compute_efficiency_metrics


async def test_compute_efficiency_metrics_populates_weekly_trend(db, repo):
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    week1_merge = now - timedelta(days=10)
    week2_merge = now - timedelta(days=2)

    pr1 = PullRequest(
        repo_id=repo.id,
        number=201,
        title="feat: core auth",
        author_github_login="alice",
        state="merged",
        opened_at=week1_merge - timedelta(hours=6),
        merged_at=week1_merge,
        additions=80,
        deletions=20,
    )
    pr2 = PullRequest(
        repo_id=repo.id,
        number=202,
        title="fix: billing race",
        author_github_login="bob",
        state="merged",
        opened_at=week2_merge - timedelta(hours=4),
        merged_at=week2_merge,
        additions=40,
        deletions=10,
    )
    db.add_all([pr1, pr2])
    await db.flush()

    c1 = Commit(
        repo_id=repo.id,
        pull_request_id=pr1.id,
        sha="c" * 40,
        author_github_login="alice",
        message="initial auth",
        committed_at=week1_merge - timedelta(hours=10),
        raw_diff_object_key="k_w1",
    )
    c2 = Commit(
        repo_id=repo.id,
        pull_request_id=pr2.id,
        sha="d" * 40,
        author_github_login="bob",
        message="fix race",
        committed_at=week2_merge - timedelta(hours=6),
        raw_diff_object_key="k_w2",
    )
    db.add_all([c1, c2])
    await db.commit()

    report = await compute_efficiency_metrics(db, [repo.id], now - timedelta(days=21), now)

    assert report.merged_pr_count == 2
    assert len(report.weekly_trend) >= 3
    active_weeks = [w for w in report.weekly_trend if w.merged_pr_count > 0]
    assert len(active_weeks) == 2
    assert active_weeks[0].avg_cycle_time_hours == 10.0
    assert active_weeks[0].avg_pr_size_lines == 100.0
    assert active_weeks[1].avg_cycle_time_hours == 6.0
    assert active_weeks[1].avg_pr_size_lines == 50.0
