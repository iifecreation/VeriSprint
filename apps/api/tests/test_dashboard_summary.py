"""Tests for GET /dashboard/summary rich 30-day repository telemetry."""
from datetime import datetime, timedelta, timezone

from app.db.models import Commit, PullRequest, Ticket
from app.routers.dashboard import dashboard_summary


async def test_dashboard_summary_includes_real_git_and_pr_telemetry(db, repo):
    now = datetime.now(timezone.utc)
    t1 = Ticket(repo_id=repo.id, key="ENG-10", title="Auth", status="in_progress")
    c1 = Commit(
        repo_id=repo.id,
        sha="a" * 40,
        author_github_login="alice",
        message="ENG-10 add auth",
        committed_at=now - timedelta(days=2),
        raw_diff_object_key="k1",
        linked_ticket_key="ENG-10",
    )
    c2 = Commit(
        repo_id=repo.id,
        sha="b" * 40,
        author_github_login="bob",
        message="refactor helper",
        committed_at=now - timedelta(days=1),
        raw_diff_object_key="k2",
        linked_ticket_key=None,
    )
    pr_open = PullRequest(
        repo_id=repo.id,
        number=101,
        title="WIP caching",
        author_github_login="alice",
        state="open",
        opened_at=now - timedelta(hours=6),
    )
    pr_merged = PullRequest(
        repo_id=repo.id,
        number=100,
        title="ENG-10 login",
        author_github_login="alice",
        state="merged",
        opened_at=now - timedelta(days=3),
        merged_at=now - timedelta(days=2),
        linked_ticket_key="ENG-10",
    )
    db.add_all([t1, c1, c2, pr_open, pr_merged])
    await db.commit()

    summary = await dashboard_summary(repo=repo, db=db)

    assert summary["ticket_count"] == 1
    assert summary["commits_30d"] == 2
    assert summary["orphan_commits"] == 1
    assert summary["open_prs"] == 1
    assert summary["merged_prs_30d"] == 1
    assert summary["active_contributors_30d"] == 2
    assert summary["last_commit_at"] is not None
    assert len(summary["daily_activity"]) == 14
    assert sum(d["commits"] for d in summary["daily_activity"]) == 2
    assert sum(d["merged_prs"] for d in summary["daily_activity"]) == 1
