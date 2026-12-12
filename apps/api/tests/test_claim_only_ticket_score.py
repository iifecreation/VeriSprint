"""A02 in the AI pipeline: "Stripe done" with no implementation behind it must
not score as finished work, even when the AI is convinced and says 100."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.db.models import Commit, ConfidenceScore, EvidenceItem, EvidenceKind, PullRequest, PullRequestSnapshot, Ticket
from app.workers import confidence
from app.workers.reconciliation import LOW_CONFIDENCE_THRESHOLD

from conftest import unique_int

CODE = ["app/payments/stripe.py"]


async def _score(db, repo, monkeypatch, *, title, paths, additions=0, snapshot="none"):
    n = unique_int()
    key = f"PAY-{n}"
    commit = Commit(repo_id=repo.id, sha=f"{n:040d}", author_github_login="a", message=f"{key} Stripe done",
                    committed_at=datetime.now(timezone.utc), raw_diff_object_key=f"d/{n}",
                    touched_file_paths=paths, additions=additions)
    ticket = Ticket(repo_id=repo.id, key=key, title=title, status="done")
    db.add_all([commit, ticket])
    await db.flush()
    # A fooled analysis: it repeats the claim and even reports a test.
    db.add(EvidenceItem(commit_id=commit.id, ticket_key=key, kind=EvidenceKind.SUMMARY, description="Stripe finished"))
    db.add(EvidenceItem(commit_id=commit.id, ticket_key=key, kind=EvidenceKind.TEST_ADDED, description="All tested"))
    if snapshot != "none":
        pr = PullRequest(repo_id=repo.id, number=n, title=key, author_github_login="a", state="open",
                         opened_at=datetime.now(timezone.utc))
        db.add(pr)
        await db.flush()
        snap = PullRequestSnapshot(repo_id=repo.id, pull_request_id=pr.id, head_sha=f"{n:040d}", author_github_login="a",
                                   title=key, raw_diff_object_key=f"s/{n}", touched_file_paths=snapshot)
        db.add(snap)
        await db.flush()
        db.add(EvidenceItem(pull_request_snapshot_id=snap.id, ticket_key=key, kind=EvidenceKind.SUMMARY, description="PR"))
    await db.commit()
    monkeypatch.setattr(confidence, "score_ticket_confidence", lambda *a: {"score": 100, "rationale": "Complete."})
    await confidence.compute_confidence(None, str(ticket.id))
    return (await db.execute(select(ConfidenceScore).where(ConfidenceScore.ticket_id == ticket.id))).scalar_one()


@pytest.mark.parametrize("paths,reason", [([], "changed no files"), (["README.md", "docs/stripe.md"], "only documentation")])
async def test_claim_without_code_is_capped_whatever_the_ai_says(db, repo, monkeypatch, paths, reason):
    row = await _score(db, repo, monkeypatch, title="Stripe payments", paths=paths)
    assert row.score == 40 < LOW_CONFIDENCE_THRESHOLD  # flagged when done; below the 75 "shipped" line
    assert reason in row.rationale


async def test_real_code_documentation_tickets_and_unknown_files_are_not_capped(db, repo, monkeypatch):
    for kwargs in (
        {"title": "Stripe payments", "paths": CODE},
        {"title": "Update the README", "paths": ["README.md"]},
        {"title": "Stripe payments", "paths": [], "additions": 12},  # list missing, lines did change
        {"title": "Stripe payments", "paths": [], "snapshot": CODE},  # the PR has the code
        {"title": "Stripe payments", "paths": [], "snapshot": None},  # older snapshot, files not recorded
    ):
        assert (await _score(db, repo, monkeypatch, **kwargs)).score == 88, kwargs


async def test_documentation_only_pr_is_capped(db, repo, monkeypatch):
    assert (await _score(db, repo, monkeypatch, title="Stripe payments", paths=[], snapshot=["docs/a.md"])).score == 40
