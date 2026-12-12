"""
Cross-tenant evidence isolation regression tests (security fix): EvidenceItem
rows are linked to tickets only by a bare `ticket_key` string ("ENG-123"),
which is unique per repo, not globally. Before the fix, every query that
selected EvidenceItem by ticket_key alone (confidence scoring, drift,
reconciliation, the ticket impact map, the MCP evidence tool) happily mixed
another workspace's same-key evidence into a tenant's results.

Each test seeds the collision: two workspaces, two repos, the same ticket
key in each, evidence on both sides — then asserts only the owning repo's
evidence is used.
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text

from app.auth.security import hash_api_token
from app.db.models import (
    Commit,
    ConfidenceScore,
    EvidenceItem,
    EvidenceKind,
    ReconciliationFlag,
    ReconciliationFlagType,
    Repo,
    Ticket,
    WorkspaceStatus,
)
from app.routers.tickets import get_impact_map
from app.workers.confidence import compute_confidence
from app.workers.drift import detect_ticket_drift
from app.workers.reconciliation import reconcile_ticket
from app.mcp_server import get_ticket_evidence, list_tickets as mcp_list_tickets

from conftest import unique_int

NOW = datetime.now(timezone.utc)
KEY = "ENG-123"  # deliberately identical in both workspaces


@pytest.fixture
async def pipeline_cleanup(db, workspace, other_workspace):
    """Tears down evidence-pipeline rows the shared conftest teardown doesn't
    know about (evidence_items hang off commits, confidence_scores and
    reconciliation_flags off tickets — none of them carry repo_id directly,
    so conftest's repo_id-driven cascade would otherwise hit FK walls).
    Runs before the workspace fixtures' own teardown (dependency order)."""
    yield

    ws_ids = [workspace.id, other_workspace.id]
    repo_ids_subq = select(Repo.id).where(Repo.workspace_id.in_(ws_ids))
    commit_ids_subq = select(Commit.id).where(Commit.repo_id.in_(repo_ids_subq))
    ticket_ids_subq = select(Ticket.id).where(Ticket.repo_id.in_(repo_ids_subq))

    # Materialize the subquery ids in Python — asyncpg parameter binding for
    # IN-clauses of scalar subqueries differs across SQLAlchemy versions, and
    # these are tiny sets.
    commit_ids = [row for (row,) in (await db.execute(commit_ids_subq)).all()]
    ticket_ids = [row for (row,) in (await db.execute(ticket_ids_subq)).all()]
    if commit_ids:
        await db.execute(
            text("DELETE FROM evidence_items WHERE commit_id = ANY(:ids)"),
            {"ids": commit_ids},
        )
    if ticket_ids:
        await db.execute(
            text("DELETE FROM confidence_scores WHERE ticket_id = ANY(:ids)"),
            {"ids": ticket_ids},
        )
        await db.execute(
            text("DELETE FROM reconciliation_flags WHERE ticket_id = ANY(:ids)"),
            {"ids": ticket_ids},
        )
    await db.commit()


def _make_repo(db, workspace_obj):
    return Repo(
        workspace_id=workspace_obj.id,
        github_repo_id=unique_int(),
        full_name=f"test-org/repo-{unique_int()}",
    )


def _make_commit(db, repo, tag, *, linked_key=KEY):
    return Commit(
        repo_id=repo.id,
        sha=f"{tag}{'0' * (40 - len(tag))}"[:40],
        author_github_login=f"author-{tag}",
        message=f"work on {KEY}",
        committed_at=NOW - timedelta(hours=1),
        raw_diff_object_key=f"diffs/{tag}",
        linked_ticket_key=linked_key,
    )


def _make_evidence(db, commit, tag, *, file_path=None, kind=EvidenceKind.TEST_ADDED, ticket_key=KEY):
    return EvidenceItem(
        commit_id=commit.id,
        ticket_key=ticket_key,
        kind=kind,
        description=f"{tag} evidence item",
        file_path=file_path,
    )


def _make_ticket(db, repo, *, status="in_progress", acceptance_criteria=None):
    return Ticket(
        repo_id=repo.id,
        key=KEY,
        title="Shared-key ticket",
        status=status,
        acceptance_criteria=acceptance_criteria,
    )


async def _seed_two_tenants(db, workspace, other_workspace):
    """Two workspaces, one repo each, ticket ENG-123 in both, one evidence
    item per repo referencing that key. Returns (a, b) namespace objects."""
    repo_a, repo_b = _make_repo(db, workspace), _make_repo(db, other_workspace)
    db.add_all([repo_a, repo_b])
    await db.flush()

    ticket_a, ticket_b = _make_ticket(db, repo_a), _make_ticket(db, repo_b)
    db.add_all([ticket_a, ticket_b])
    await db.flush()

    commit_a, commit_b = _make_commit(db, repo_a, "a"), _make_commit(db, repo_b, "b")
    db.add_all([commit_a, commit_b])
    await db.flush()

    evidence_a = _make_evidence(db, commit_a, "ws-a", file_path="src/a.py")
    evidence_b = _make_evidence(db, commit_b, "ws-b", file_path="src/b.py")
    db.add_all([evidence_a, evidence_b])
    await db.commit()

    return (repo_a, ticket_a, commit_a, evidence_a), (repo_b, ticket_b, commit_b, evidence_b)


async def test_confidence_uses_only_own_workspace_evidence(
    db, workspace, other_workspace, pipeline_cleanup, monkeypatch
):
    (_repo_a, ticket_a, _commit_a, evidence_a), (_repo_b, _ticket_b, _commit_b, evidence_b) = (
        await _seed_two_tenants(db, workspace, other_workspace)
    )

    captured: list[list[dict]] = []

    def fake_scorer(title, status, evidence):
        captured.append(evidence)
        return {"score": 42, "rationale": "stubbed"}

    monkeypatch.setattr("app.workers.confidence.score_ticket_confidence", fake_scorer)

    await compute_confidence(None, str(ticket_a.id))

    score = (
        await db.execute(
            select(ConfidenceScore)
            .where(ConfidenceScore.ticket_id == ticket_a.id)
            .order_by(ConfidenceScore.computed_at.desc())
        )
    ).scalars().first()
    assert score is not None
    # The persisted ID list is the strongest assertion: the foreign
    # workspace's evidence item must not appear in workspace A's score.
    assert score.evidence_item_ids == [str(evidence_a.id)]
    assert str(evidence_b.id) not in score.evidence_item_ids
    assert captured[0] and all("ws-a" in e["description"] for e in captured[0])


async def test_drift_analyzes_only_own_workspace_evidence(
    db, workspace, other_workspace, pipeline_cleanup, monkeypatch
):
    (_repo_a, ticket_a, _commit_a, _evidence_a), (_repo_b, _ticket_b, _commit_b, _evidence_b) = (
        await _seed_two_tenants(db, workspace, other_workspace)
    )
    ticket_a.acceptance_criteria = "Implement the checkout flow"
    await db.commit()

    captured: list[list[dict]] = []

    def fake_analyzer(title, criteria, evidence):
        captured.append(evidence)
        return {"drifted": True, "explanation": "stubbed drift"}

    monkeypatch.setattr("app.workers.drift.analyze_drift", fake_analyzer)

    await detect_ticket_drift(None, str(ticket_a.id))

    assert captured and all("ws-a" in e["description"] for e in captured[0])
    assert all("ws-b" not in e["description"] for e in captured[0])

    flag = (
        await db.execute(
            select(ReconciliationFlag).where(
                ReconciliationFlag.ticket_id == ticket_a.id,
                ReconciliationFlag.flag_type == ReconciliationFlagType.TICKET_DRIFT,
            )
        )
    ).scalars().first()
    assert flag is not None


async def test_reconciliation_counts_only_own_workspace_evidence(
    db, workspace, other_workspace, pipeline_cleanup
):
    """Ticket A is 'done' with no evidence in its own repo — the only
    same-key evidence lives in workspace B. The foreign rows must NOT
    suppress the CLAIMED_NOT_SHIPPED flag (which the unscoped count did)."""
    (_repo_a, ticket_a, _commit_a, evidence_a), (_repo_b, _ticket_b, _commit_b, _evidence_b) = (
        await _seed_two_tenants(db, workspace, other_workspace)
    )
    ticket_a.status = "done"
    # Workspace A must genuinely have no evidence of its own for the key —
    # the foreign workspace's same-key evidence is the only thing that could
    # (wrongly, pre-fix) suppress the claimed-not-shipped flag.
    await db.delete(evidence_a)
    await db.commit()

    await reconcile_ticket(None, str(ticket_a.id))

    flags = (
        await db.execute(select(ReconciliationFlag).where(ReconciliationFlag.ticket_id == ticket_a.id))
    ).scalars().all()
    types = {f.flag_type for f in flags}
    assert ReconciliationFlagType.CLAIMED_NOT_SHIPPED in types
    assert ReconciliationFlagType.SHIPPED_NOT_CLAIMED not in types


async def test_reconciliation_foreign_evidence_does_not_flag_ticket(
    db, workspace, other_workspace, pipeline_cleanup
):
    """Inverse: workspace B's evidence under the same key must not make
    workspace A's 'todo' ticket look shipped."""
    (_repo_a, ticket_a, _commit_a, evidence_a), (_repo_b, _ticket_b, _commit_b, _evidence_b) = (
        await _seed_two_tenants(db, workspace, other_workspace)
    )
    ticket_a.status = "todo"
    # No own-repo evidence for the key at all — remove workspace A's item.
    await db.delete(evidence_a)
    await db.commit()

    await reconcile_ticket(None, str(ticket_a.id))

    flags = (
        await db.execute(select(ReconciliationFlag).where(ReconciliationFlag.ticket_id == ticket_a.id))
    ).scalars().all()
    assert flags == []  # foreign evidence alone must not trigger anything


async def test_mcp_evidence_tool_does_not_leak_cross_workspace(
    db, workspace, other_workspace, pipeline_cleanup
):
    (repo_a, _ticket_a, _commit_a, evidence_a), (repo_b, _ticket_b, _commit_b, evidence_b) = (
        await _seed_two_tenants(db, workspace, other_workspace)
    )
    token_a, token_b = f"tok-{unique_int()}", f"tok-{unique_int()}"
    workspace.mcp_token_hash = hash_api_token(token_a)
    other_workspace.mcp_token_hash = hash_api_token(token_b)
    await db.commit()

    result = await get_ticket_evidence(token_a, repo_a.full_name, KEY)
    descriptions = [e["description"] for e in result["evidence"]]
    assert descriptions == [evidence_a.description]
    assert all("ws-b" not in d for d in descriptions)
    assert result["key"] == KEY

    # And the other token sees only its own side.
    result_b = await get_ticket_evidence(token_b, repo_b.full_name, KEY)
    assert [e["description"] for e in result_b["evidence"]] == [evidence_b.description]


async def test_impact_map_excludes_foreign_evidence(
    db, workspace, other_workspace, pipeline_cleanup
):
    (_repo_a, ticket_a, _commit_a, _evidence_a), (_repo_b, _ticket_b, _commit_b, _evidence_b) = (
        await _seed_two_tenants(db, workspace, other_workspace)
    )

    entries = await get_impact_map(ticket=ticket_a, db=db)
    paths = [e.file_path for e in entries]
    assert "src/a.py" in paths
    assert "src/b.py" not in paths


async def test_mcp_rejects_inactive_workspace_and_batches_ticket_scores(
    db, workspace, other_workspace, pipeline_cleanup
):
    (repo_a, ticket_a, _, _), _ = await _seed_two_tenants(db, workspace, other_workspace)
    token_a = f"tok-{unique_int()}"
    workspace.mcp_token_hash = hash_api_token(token_a)
    db.add(ConfidenceScore(ticket_id=ticket_a.id, score=85, rationale="verified"))
    await db.commit()

    rows = await mcp_list_tickets(token_a, repo_a.full_name)
    assert len(rows) == 1
    assert rows[0]["confidence_score"] == 85

    workspace.status = WorkspaceStatus.SUSPENDED
    await db.commit()
    try:
        with pytest.raises(ValueError, match="inactive"):
            await get_ticket_evidence(token_a, repo_a.full_name, KEY)
        with pytest.raises(ValueError, match="Invalid or revoked"):
            await mcp_list_tickets("", repo_a.full_name)
    finally:
        workspace.status = WorkspaceStatus.ACTIVE
        await db.commit()
