"""
Shared pytest fixtures: every test gets a real `AsyncSession` against the
same local Postgres instance app/db/session.py uses (DATABASE_URL from
.env) — genuine SQL, not a mock, not SQLite. Needs the real dev Postgres
running (`docker-compose up -d` from the repo root) and migrated (`alembic
upgrade head`) — same prerequisite as running the app itself, not a
separate test database.

Isolation is explicit cleanup, not a rolled-back transaction: an
AsyncSession-per-savepoint pattern was tried first and proved flaky with
this driver stack (asyncpg + greenlet), repeatedly throwing "another
operation is in progress" on teardown. Explicit cascade-delete is the same
pattern every manual verification pass during this project's development
already used successfully (see README's "What's genuinely verified"
section) — the `workspace` fixture deletes everything it created, in FK
order, whether or not the test itself called `db.commit()`.
"""
import itertools
import random
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.rate_limit import _client as _rate_limit_redis
from app.db.models import PullRequest, Repo, Ticket, Workspace
from app.db.session import AsyncSessionLocal

_id_counter = itertools.count(random.randint(10_000_000, 99_000_000))


def unique_int() -> int:
    """A fresh int per call, unique within this test process — for columns
    like github_installation_id/github_repo_id that carry a unique index."""
    return next(_id_counter)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _clear_rate_limit_keys() -> AsyncIterator[None]:
    """Reset Redis auth rate-limit buckets before/after each test session so repeated runs never flake."""
    client = _rate_limit_redis()
    keys = [k async for k in client.scan_iter("ratelimit:*")]
    if keys:
        await client.delete(*keys)
    yield
    keys = [k async for k in client.scan_iter("ratelimit:*")]
    if keys:
        await client.delete(*keys)


@pytest_asyncio.fixture
async def db() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session


# Tables with their own direct `repo_id` column — child -> ... -> parent,
# FK-safe order for tearing down everything a test might have created off
# one repo. New Phase tables get appended here, not inserted into the
# per-test bodies — one place to keep current.
_CLEANUP_TABLES_BY_REPO = [
    "chat_queries", "deployments", "audit_log_entries", "team_goals", "tickets", "report_documents",
    "code_line_fingerprints",  # FK to commits.id — must clear before "commits" below
    "commits", "pull_request_snapshots", "pull_requests", "sprints",
]
_CLEANUP_TABLES_BY_WORKSPACE = ["runtime_jobs", "runtime_test_targets", "error_events", "pr_check_runs", "usage_ledger", "assurance_projects", "integrations", "team_goals", "teams", "services", "audit_log_entries", "subscriptions", "users"]
# Tables one join away from repo_id — cleaned up before _CLEANUP_TABLES_BY_REPO
# deletes their parent row.
_CLEANUP_JOINED_DELETES = [
    # Milestones reference report versions, so they go before report_documents.
    "DELETE FROM milestones WHERE workspace_id = :w",
    "DELETE FROM confidence_scores WHERE ticket_id IN ("
    "SELECT id FROM tickets WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w))",
    "DELETE FROM reconciliation_flags WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w) "
    "OR ticket_id IN (SELECT id FROM tickets WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w))",
    "DELETE FROM evidence_items WHERE commit_id IN ("
    "SELECT id FROM commits WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w)) "
    "OR pull_request_snapshot_id IN ("
    "SELECT id FROM pull_request_snapshots WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w))",
    "DELETE FROM pull_request_reviews WHERE pull_request_id IN ("
    "SELECT id FROM pull_requests WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w))",
    "DELETE FROM ticket_status_changes WHERE ticket_id IN ("
    "SELECT id FROM tickets WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w))",
    "DELETE FROM client_portal_links WHERE workspace_id = :w",
    "DELETE FROM refresh_tokens WHERE subject_type = 'user' AND subject_id IN ("
    "SELECT id FROM users WHERE workspace_id = :w)",
]


@pytest_asyncio.fixture
async def workspace(db) -> AsyncIterator[Workspace]:
    ws = Workspace(
        name="test-workspace", github_installation_id=unique_int(), account_login=f"test-{unique_int()}",
        # Mirrors app/routers/github_app.py: every real workspace starts with an active trial.
        trial_ends_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    db.add(ws)
    await db.flush()
    ws_id = ws.id
    await db.commit()

    yield ws

    for stmt in _CLEANUP_JOINED_DELETES:
        await db.execute(text(stmt), {"w": ws_id})
    for table in _CLEANUP_TABLES_BY_REPO:
        await db.execute(
            text(f"DELETE FROM {table} WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w)"),  # table name from a fixed internal list, never user input
            {"w": ws_id},
        )
    # Unset repos.service_id (Phase 7) before deleting `services` below — the
    # FK the other direction would otherwise block it.
    await db.execute(text("UPDATE repos SET service_id = NULL WHERE workspace_id = :w"), {"w": ws_id})
    for table in _CLEANUP_TABLES_BY_WORKSPACE:
        await db.execute(text(f"DELETE FROM {table} WHERE workspace_id = :w"), {"w": ws_id})
    await db.execute(text("DELETE FROM repos WHERE workspace_id = :w"), {"w": ws_id})
    await db.execute(text("DELETE FROM workspaces WHERE id = :w"), {"w": ws_id})
    await db.commit()


@pytest_asyncio.fixture
async def other_workspace(db) -> AsyncIterator[Workspace]:
    """A second, independent workspace — for cross-tenant isolation tests.
    Same teardown discipline as `workspace`, just not reused as broadly."""
    ws = Workspace(
        name="other-test-workspace", github_installation_id=unique_int(), account_login=f"test-{unique_int()}",
        trial_ends_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    db.add(ws)
    await db.flush()
    ws_id = ws.id
    await db.commit()

    yield ws

    for stmt in _CLEANUP_JOINED_DELETES:
        await db.execute(text(stmt), {"w": ws_id})
    for table in _CLEANUP_TABLES_BY_REPO:
        await db.execute(
            text(f"DELETE FROM {table} WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w)"),  # table name from a fixed internal list, never user input
            {"w": ws_id},
        )
    await db.execute(text("UPDATE repos SET service_id = NULL WHERE workspace_id = :w"), {"w": ws_id})
    for table in _CLEANUP_TABLES_BY_WORKSPACE:
        await db.execute(text(f"DELETE FROM {table} WHERE workspace_id = :w"), {"w": ws_id})
    await db.execute(text("DELETE FROM repos WHERE workspace_id = :w"), {"w": ws_id})
    await db.execute(text("DELETE FROM workspaces WHERE id = :w"), {"w": ws_id})
    await db.commit()


@pytest_asyncio.fixture
async def repo(db, workspace) -> Repo:
    r = Repo(workspace_id=workspace.id, github_repo_id=unique_int(), full_name=f"test-org/repo-{unique_int()}")
    db.add(r)
    await db.flush()
    await db.commit()
    return r


def make_pr(repo_id, number, author, *, additions=10, deletions=0, changed_files=1, opened_at=None, merged_at=None, state="merged"):
    """A merged PR with sane timestamp defaults — most tests only care about
    the fields they explicitly pass."""
    now = datetime.now(timezone.utc)
    opened_at = opened_at or (now - timedelta(days=1))
    if state == "merged" and merged_at is None:
        merged_at = opened_at + timedelta(hours=2)
    return PullRequest(
        repo_id=repo_id, number=number, title=f"PR #{number}", author_github_login=author, state=state,
        opened_at=opened_at, merged_at=merged_at, additions=additions, deletions=deletions, changed_files=changed_files,
    )


def make_ticket(repo_id, key, *, title="Test ticket", status="in_progress"):
    return Ticket(repo_id=repo_id, key=key, title=title, status=status)


@pytest_asyncio.fixture
async def enable_flag():
    """Turn a feature flag on for one workspace for the length of a test.

    The hidden-module flags are seeded (disabled) by migration e5a9c3d1f702,
    so tests add the workspace to the row's allowlist and take it out again
    afterwards rather than creating rows."""
    from app.db.models import FeatureFlag

    touched: list[tuple[str, str]] = []

    async def _enable(key: str, workspace_id) -> None:
        async with AsyncSessionLocal() as s:
            flag = (await s.execute(select(FeatureFlag).where(FeatureFlag.key == key))).scalar_one()
            flag.enabled_workspace_ids = [*flag.enabled_workspace_ids, str(workspace_id)]
            await s.commit()
        touched.append((key, str(workspace_id)))

    yield _enable

    async with AsyncSessionLocal() as s:
        for key, ws in touched:
            flag = (await s.execute(select(FeatureFlag).where(FeatureFlag.key == key))).scalar_one()
            flag.enabled_workspace_ids = [w for w in flag.enabled_workspace_ids if w != ws]
        await s.commit()


async def confirm_draft_baseline(db, project_id, user):
    """Confirm a project's newest draft baseline, accepting every candidate as
    written. Projects created from a spec start with a draft (Phase 3, A01)."""
    from sqlalchemy import select

    from app import requirements_baseline
    from app.db.models import AssuranceProject, RequirementBaseline

    draft = (await db.execute(select(RequirementBaseline).where(
        RequirementBaseline.project_id == project_id, RequirementBaseline.status == "draft")
        .order_by(RequirementBaseline.version.desc()).limit(1))).scalar_one()
    project = await db.get(AssuranceProject, project_id)
    await requirements_baseline.confirm(db, draft, project, user, lock_version=draft.lock_version,
                                        accept_as_written=[r["key"] for r in draft.requirements_json])
    await db.commit()
