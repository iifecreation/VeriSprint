"""
Tests for:
  1. pgvector cosine similarity retrieval + FTS fallback + tenant isolation in Repo Chat
  2. Deterministic evidence-based Confidence Score formula and graceful LLM fallback
  3. Jira & Linear ticket synchronization (upsert, TicketStatusChange logging, RBAC, outbox)
"""
from datetime import datetime, timedelta, timezone

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.auth.secrets_crypto import encrypt_config_secrets
from app.auth.security import create_access_token
from app.confidence_formula import compute_deterministic_confidence
from app.db.evidence_queries import verify_evidence_item_hash
from app.db.models import (
    Commit,
    ConfidenceScore,
    EvidenceItem,
    EvidenceKind,
    Integration,
    IntegrationStatus,
    Repo,
    Ticket,
    TicketStatusChange,
    User,
    UserRole,
)
from app.db.session import AsyncSessionLocal
from app import repo_chat
from app.integrations import llm_client
from app.main import app
from app.workers import confidence as confidence_worker
from app.workers import ticket_sync as ticket_sync_worker

from conftest import unique_int


def _bearer(user: User) -> dict[str, str]:
    token = create_access_token(
        user_id=user.id,
        workspace_id=user.workspace_id,
        role=user.role.value,
        token_version=user.token_version,
    )
    return {"Authorization": f"Bearer {token}"}


def _unit_vec(index: int, dims: int = 1536) -> list[float]:
    vec = [0.0] * dims
    vec[index] = 1.0
    return vec


# ---------------------------------------------------------------------------
# 1. pgvector cosine retrieval + FTS fallback + tenant isolation
# ---------------------------------------------------------------------------


async def test_repo_chat_uses_pgvector_cosine_and_fts_fallback_scoped_to_repo(
    db, workspace, other_workspace, repo, monkeypatch
):
    other_repo = Repo(
        workspace_id=other_workspace.id, github_repo_id=unique_int(), full_name=f"other-org/repo-{unique_int()}"
    )
    db.add(other_repo)
    await db.flush()

    own_commit = Commit(
        repo_id=repo.id,
        sha=f"{unique_int():040d}"[:40],
        author_github_login="alice",
        message="work",
        committed_at=datetime.now(timezone.utc),
        raw_diff_object_key="diffs/own",
    )
    other_commit = Commit(
        repo_id=other_repo.id,
        sha=f"{unique_int():040d}"[:40],
        author_github_login="eve",
        message="foreign",
        committed_at=datetime.now(timezone.utc),
        raw_diff_object_key="diffs/other",
    )
    db.add_all([own_commit, other_commit])
    await db.flush()

    ev_older_match = EvidenceItem(
        commit_id=own_commit.id,
        kind=EvidenceKind.SUMMARY,
        description="Implemented PostgreSQL connection pooling and failover retry logic",
        embedding=_unit_vec(0),
        # Strictly older than ev_newer_other so recency order alone would have ranked it second.
        created_at=datetime.now(timezone.utc) - timedelta(days=5),
    )
    ev_newer_other = EvidenceItem(
        commit_id=own_commit.id,
        kind=EvidenceKind.SUMMARY,
        description="Updated CSS button padding on marketing banner",
        embedding=_unit_vec(1),
    )
    ev_foreign = EvidenceItem(
        commit_id=other_commit.id,
        kind=EvidenceKind.SUMMARY,
        description="FOREIGN_TENANT_SECRET_MATCH PostgreSQL connection pooling",
        embedding=_unit_vec(0),
    )
    db.add_all([ev_older_match, ev_newer_other, ev_foreign])
    await db.commit()

    # pgvector branch: [1, 0, ...] is ev_older_match (distance 0); ev_newer_other (distance 1) is past the
    # relevance limit, and the other tenant's identical vector is out of scope.
    monkeypatch.setattr(llm_client, "embed_text", lambda q: _unit_vec(0))
    vec_hits = await repo_chat.retrieve_relevant_evidence(repo.id, "anything", limit=5)
    assert [h.id for h in vec_hits] == [ev_older_match.id]

    # Keyword branch (no embedding provider): any-word match ranks the lexical hit; nothing foreign.
    monkeypatch.setattr(llm_client, "embed_text", lambda q: None)
    fts_hits = await repo_chat.retrieve_relevant_evidence(repo.id, "How does PostgreSQL failover work?", limit=5)
    assert [h.id for h in fts_hits] == [ev_older_match.id]


# ---------------------------------------------------------------------------
# 2. Deterministic Confidence Score formula
# ---------------------------------------------------------------------------


def test_deterministic_confidence_formula_values():
    assert compute_deterministic_confidence([]).score == 0

    only_summary = [EvidenceItem(kind=EvidenceKind.SUMMARY, description="Added endpoint")]
    assert compute_deterministic_confidence(only_summary).score == 50

    with_tests = [
        EvidenceItem(kind=EvidenceKind.SUMMARY, description="Added endpoint"),
        EvidenceItem(kind=EvidenceKind.TEST_ADDED, description="Unit tests"),
        EvidenceItem(kind=EvidenceKind.CALL_GRAPH_CHANGE, description="Wired router"),
    ]
    assert compute_deterministic_confidence(with_tests).score == 90

    risky_missing = [
        EvidenceItem(kind=EvidenceKind.SUMMARY, description="Changed auth"),
        EvidenceItem(kind=EvidenceKind.TEST_MISSING, description="No tests"),
        EvidenceItem(kind=EvidenceKind.RISK, description="Unchecked input"),
    ]
    assert compute_deterministic_confidence(risky_missing).score == 20

    # A missing-test note is resolved by a test added for the same ticket,
    # and reviewer risk notes only nudge the score (finished, tested work
    # used to land at ~50/100).
    tested_with_notes = [
        EvidenceItem(kind=EvidenceKind.SUMMARY, description="Fixed leak"),
        EvidenceItem(kind=EvidenceKind.TEST_ADDED, description="Regression test"),
        EvidenceItem(kind=EvidenceKind.TEST_MISSING, description="Edge case untested"),
        EvidenceItem(kind=EvidenceKind.CALL_GRAPH_CHANGE, description="New finally block"),
        EvidenceItem(kind=EvidenceKind.RISK, description="Behaviour change"),
        EvidenceItem(kind=EvidenceKind.RISK, description="Null handling"),
    ]
    assert compute_deterministic_confidence(tested_with_notes).score == 80


def test_confidence_blends_evidence_with_claim_match_review():
    from app.confidence_formula import blend_with_claim_match

    evidence = compute_deterministic_confidence([EvidenceItem(kind=EvidenceKind.SUMMARY, description="Added endpoint")])
    assert blend_with_claim_match(evidence, None) == (50, evidence.rationale)
    score, rationale = blend_with_claim_match(evidence, 90)
    assert score == 70
    assert "evidence formula 50" in rationale and "claim-match review 90" in rationale
    # No evidence at all stays 0 — the LLM can't vouch for work it never saw.
    empty = compute_deterministic_confidence([])
    assert blend_with_claim_match(empty, 95)[0] == 0


async def test_compute_confidence_uses_formula_and_degrades_without_llm(db, repo, monkeypatch):
    commit = Commit(
        repo_id=repo.id,
        sha=f"{unique_int():040d}"[:40],
        author_github_login="alice",
        message="ENG-555 implement feature",
        committed_at=datetime.now(timezone.utc),
        raw_diff_object_key="diffs/conf",
        touched_file_paths=["app/feature.py", "tests/test_feature.py"],
        linked_ticket_key="ENG-555",
    )
    ticket = Ticket(repo_id=repo.id, key="ENG-555", title="Feature", status="done")
    db.add_all([commit, ticket])
    await db.flush()

    db.add_all([
        EvidenceItem(commit_id=commit.id, ticket_key="ENG-555", kind=EvidenceKind.SUMMARY, description="Feature code"),
        EvidenceItem(commit_id=commit.id, ticket_key="ENG-555", kind=EvidenceKind.TEST_ADDED, description="Tests added"),
    ])
    await db.commit()

    def _no_llm(*args, **kwargs):
        raise RuntimeError("ANTHROPIC_API_KEY not configured")

    monkeypatch.setattr(confidence_worker, "score_ticket_confidence", _no_llm)
    await confidence_worker.compute_confidence({}, str(ticket.id))

    score_row = (
        await db.execute(select(ConfidenceScore).where(ConfidenceScore.ticket_id == ticket.id))
    ).scalar_one()
    assert score_row.score == 75
    assert "75/100 via evidence formula" in score_row.rationale


# ---------------------------------------------------------------------------
# 3. Jira & Linear ticket synchronization
# ---------------------------------------------------------------------------


async def test_jira_and_linear_ticket_sync_upserts_logs_transitions_and_enforces_rbac(
    db, workspace, repo, monkeypatch
):
    workspace.trial_ends_at = datetime.now(timezone.utc) + timedelta(days=5)
    admin = User(
        github_id=unique_int(),
        github_login="sync-admin",
        email=f"sync-admin-{unique_int()}@example.com",
        role=UserRole.WORKSPACE_ADMIN,
        workspace_id=workspace.id,
    )
    dev = User(
        github_id=unique_int(),
        github_login="sync-dev",
        email=f"sync-dev-{unique_int()}@example.com",
        role=UserRole.DEVELOPER,
        workspace_id=workspace.id,
    )
    existing_ticket = Ticket(repo_id=repo.id, key="ENG-101", title="Old title", status="todo", source="manual")
    jira_int = Integration(
        workspace_id=workspace.id,
        provider="jira",
        status=IntegrationStatus.CONNECTED,
        config_json=encrypt_config_secrets(
            {"base_url": "https://acme.atlassian.net", "api_token": "jira-tok", "email": "bot@acme.com"}
        ),
    )
    linear_int = Integration(
        workspace_id=workspace.id,
        provider="linear",
        status=IntegrationStatus.CONNECTED,
        config_json=encrypt_config_secrets({"api_key": "lin_api_secret"}),
    )
    db.add_all([admin, dev, existing_ticket, jira_int, linear_int])
    await db.commit()

    enqueued: list[tuple[str, tuple]] = []

    async def _fake_enqueue(job_name: str, *args, **kwargs):
        enqueued.append((job_name, args))

    monkeypatch.setattr("app.queue.outbox.enqueue", _fake_enqueue)

    async def _fake_jira(project_key, *, base_url=None, api_token=None, email=None):
        assert base_url == "https://acme.atlassian.net"
        assert api_token == "jira-tok"
        assert email == "bot@acme.com"
        return [
            {"key": "ENG-101", "title": "Updated Jira title", "description": "desc", "status": "done"},
            {"key": "ENG-102", "title": "New Jira ticket", "description": None, "status": "in_progress"},
        ]

    async def _fake_linear(*, api_key=None, team_key=None):
        assert api_key == "lin_api_secret"
        return [
            {"key": "LIN-1", "title": "Linear issue", "description": "from linear", "status": "todo"},
        ]

    monkeypatch.setattr(ticket_sync_worker, "fetch_jira_issues", _fake_jira)
    monkeypatch.setattr(ticket_sync_worker, "fetch_linear_issues", _fake_linear)

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            forbidden = await client.post(
                "/tickets/sync",
                headers=_bearer(dev),
                json={"repo_id": str(repo.id), "provider": "jira", "project_key": "ENG"},
            )
            assert forbidden.status_code == 403

            jira_res = await client.post(
                "/tickets/sync",
                headers=_bearer(admin),
                json={"repo_id": str(repo.id), "provider": "jira", "project_key": "ENG"},
            )
            assert jira_res.status_code == 200
            assert jira_res.json() == {"provider": "jira", "created": 1, "updated": 1, "total": 2}

            linear_res = await client.post(
                "/tickets/sync",
                headers=_bearer(admin),
                json={"repo_id": str(repo.id), "provider": "linear"},
            )
            assert linear_res.status_code == 200
            assert linear_res.json() == {"provider": "linear", "created": 1, "updated": 0, "total": 1}

        repo_id = repo.id
        existing_ticket_id = existing_ticket.id
        async with AsyncSessionLocal() as verify_db:
            tickets = {
                t.key: t
                for t in (await verify_db.execute(select(Ticket).where(Ticket.repo_id == repo_id))).scalars().all()
            }
            assert tickets["ENG-101"].status == "done"
            assert tickets["ENG-101"].title == "Updated Jira title"
            assert tickets["ENG-101"].source == "jira"
            assert tickets["ENG-102"].status == "in_progress"
            assert tickets["LIN-1"].source == "linear"

            changes = (
                await verify_db.execute(
                    select(TicketStatusChange).where(TicketStatusChange.ticket_id == existing_ticket_id)
                )
            ).scalars().all()
            assert len(changes) == 1
            assert changes[0].from_status == "todo"
            assert changes[0].to_status == "done"
        # Every created/transitioned ticket is both re-scored and reconciled.
        assert sorted({job_name for job_name, _ in enqueued}) == ["compute_confidence", "reconcile_ticket"]
        assert sum(1 for job_name, _ in enqueued if job_name == "reconcile_ticket") == 3
        assert sum(1 for job_name, _ in enqueued if job_name == "compute_confidence") == 3
        # R03: each job carries the ref of the ticket that changed, once per change.
        changed_ids = {str(tickets[k].id) for k in ("ENG-101", "ENG-102", "LIN-1")}
        for name in ("compute_confidence", "reconcile_ticket"):
            assert sorted(args[0] for job_name, args in enqueued if job_name == name) == sorted(changed_ids)

        # R03: syncing the same remote state again is a no-op: nothing updated, no job queued.
        enqueued.clear()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            again = await client.post("/tickets/sync", headers=_bearer(admin),
                                      json={"repo_id": str(repo_id), "provider": "jira", "project_key": "ENG"})
        assert again.json() == {"provider": "jira", "created": 0, "updated": 0, "total": 2}
        assert enqueued == []
    finally:
        await db.execute(text("DELETE FROM integrations WHERE workspace_id = :w"), {"w": workspace.id})
        await db.execute(text("DELETE FROM outbox_events"))
        await db.commit()


# ---------------------------------------------------------------------------
# 4. Append-only EvidenceItem & AuditLogEntry + integrity SHA-256 verification
# ---------------------------------------------------------------------------


async def test_evidence_item_integrity_hash_and_append_only_guard(db, repo, monkeypatch):
    import pytest
    from app.workers import analysis as analysis_worker

    commit = Commit(
        repo_id=repo.id,
        sha=f"{unique_int():040d}"[:40],
        author_github_login="alice",
        message="ENG-900 append-only",
        committed_at=datetime.now(timezone.utc),
        raw_diff_object_key="diffs/append",
        linked_ticket_key="ENG-900",
    )
    db.add(commit)
    await db.commit()

    monkeypatch.setattr(analysis_worker, "get_raw_diff", lambda key: "+def f(): pass")
    monkeypatch.setattr(
        analysis_worker,
        "analyze_commit_diff",
        lambda msg, diff: {
            "ticket_key": "ENG-900",
            "summary": "Added f()",
            "evidence_items": [{"kind": "test_added", "description": "Tested f()", "file_path": "tests/test_f.py"}],
        },
    )
    await analysis_worker.analyze_commit({}, str(commit.id))

    async with AsyncSessionLocal() as verify_db:
        items = (
            await verify_db.execute(select(EvidenceItem).where(EvidenceItem.commit_id == commit.id))
        ).scalars().all()
        assert len(items) == 2
        assert all(verify_evidence_item_hash(item) for item in items)

        items[0].description = "tampered description"
        with pytest.raises(ValueError, match="append-only"):
            await verify_db.flush()
        await verify_db.rollback()


async def test_repo_scoped_system_audit_events_get_their_workspace(db):
    """Engine events (actor=system) only pass repo_id; they must still land in
    the workspace's audit log, which is filtered by workspace."""
    from app.audit import record_audit
    from app.db.models import AuditLogEntry, Repo, Workspace

    n = unique_int()
    ws = Workspace(name=f"audit-ws-{n}", account_login=f"audit-ws-{n}", github_installation_id=n)
    db.add(ws)
    await db.flush()
    repo = Repo(workspace_id=ws.id, github_repo_id=n, full_name=f"audit-org/repo-{n}")
    db.add(repo)
    await db.flush()
    await record_audit(db, actor="system", action="confidence_score.computed", entity_type="ticket",
                       entity_id="t-1", repo_id=repo.id)
    await db.commit()
    entry = (await db.execute(select(AuditLogEntry).where(AuditLogEntry.repo_id == repo.id))).scalar_one()
    assert entry.workspace_id == ws.id


async def test_free_trial_only_analyzes_first_repo_paid_plans_all(db):
    """The marketing site promises one repo on the trial; without a limit an
    "All repositories" install could trigger thousands of paid AI analyses."""
    from app.db.models import Repo, Workspace, WorkspacePlanTier
    from app.workers.ingestion import repo_within_plan

    n = unique_int()
    ws = Workspace(name=f"limit-{n}", account_login=f"limit-{n}", github_installation_id=n)
    db.add(ws)
    await db.flush()
    from datetime import datetime, timedelta, timezone

    t0 = datetime.now(timezone.utc)
    first = Repo(workspace_id=ws.id, github_repo_id=n, full_name=f"limit-org/first-{n}", created_at=t0)
    db.add(first)
    await db.flush()
    second = Repo(workspace_id=ws.id, github_repo_id=n + 1, full_name=f"limit-org/second-{n}", created_at=t0 + timedelta(seconds=1))
    db.add(second)
    await db.commit()

    assert await repo_within_plan(db, first) is True
    assert await repo_within_plan(db, second) is False

    ws.plan_tier = WorkspacePlanTier.TEAM
    await db.commit()
    assert await repo_within_plan(db, second) is True
