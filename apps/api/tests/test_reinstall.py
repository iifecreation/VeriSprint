"""R11: reinstalling the GitHub App after an uninstall or an erasure connects
cleanly, and nothing tied to the old installation keeps working. R08: racing
discovery runs agree. S2: the limiter still limits when Redis is down."""
import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select, update

from app.audit import record_audit
from app.auth import rate_limit
from app.config import get_settings
from app.db.models import (
    AuditLogEntry,
    OutboxEvent,
    Repo,
    User,
    UserRole,
    Workspace,
    WorkspaceStatus,
)
from app.db.session import AsyncSessionLocal
from app.routers import github_app
from app.workers import ingestion
from app.workers.retention import erase_workspace_data

from conftest import unique_int


@pytest.fixture
async def gh(monkeypatch):
    """Captured outbox events, a settable repo list, and cleanup by login."""
    class State:
        n = unique_int()
        login = f"reinstall-{n}"
        visible: list[dict] = []
        queued: list[OutboxEvent] = []
        workspace_ids: set = set()

    state = State()
    state.visible, state.queued, state.workspace_ids = [], [], set()

    async def capture(_db, events):
        state.queued.extend(events)

    monkeypatch.setattr(github_app, "flush_outbox_events", capture)
    monkeypatch.setattr(ingestion, "flush_outbox_events", capture)
    monkeypatch.setattr(ingestion, "list_installation_repos", lambda _id: list(state.visible))
    yield state
    async with AsyncSessionLocal() as db:
        ids = state.workspace_ids | set(
            (await db.execute(select(Workspace.id).where(Workspace.account_login == state.login))).scalars())
        for e in state.queued:
            await db.execute(delete(OutboxEvent).where(OutboxEvent.id == e.id))
        await db.execute(update(Workspace).where(Workspace.id.in_(ids)).values(installed_by_user_id=None))
        await db.execute(delete(AuditLogEntry).where(AuditLogEntry.workspace_id.in_(ids)))
        await db.execute(delete(Repo).where(Repo.workspace_id.in_(ids)))
        await db.execute(delete(User).where(User.workspace_id.in_(ids)))
        await db.execute(delete(Workspace).where(Workspace.id.in_(ids)))
        await db.commit()


def _repos(gh, *idx):
    return [{"id": gh.n * 10 + i, "full_name": f"{gh.login}/svc-{i}"} for i in idx]


def _event(gh, action, installation_id, repos=(), sender=None):
    return {"action": action, "repositories": list(repos),
            "installation": {"id": installation_id, "account": {"login": gh.login}},
            "sender": {"id": sender or gh.n, "login": f"user-{sender or gh.n}"}}


async def _send(gh, event):
    async with AsyncSessionLocal() as db:
        handler = {"created": github_app._handle_installation_created,
                   "deleted": github_app._handle_installation_deleted}[event["action"]]
        await handler(db, event)
        ids = (await db.execute(select(Workspace.id).where(Workspace.account_login == gh.login))).scalars()
        gh.workspace_ids |= set(ids)


async def _workspaces(gh):
    async with AsyncSessionLocal() as db:
        return list((await db.execute(select(Workspace).where(Workspace.account_login == gh.login))).scalars())


async def _event_repo(gh, installation_id, i=0):
    async with AsyncSessionLocal() as db:
        return await ingestion.repo_for_event(
            db, {"installation": {"id": installation_id}, "repository": {"full_name": f"{gh.login}/svc-{i}"}})


async def test_reinstall_after_uninstall_restores_the_same_workspace(gh):
    old, new = gh.n, gh.n + 1
    await _send(gh, _event(gh, "created", old, _repos(gh, 0, 1)))
    [ws] = await _workspaces(gh)
    trial_end = ws.trial_ends_at
    await _send(gh, _event(gh, "deleted", old))

    # A colleague reinstalls, this time without svc-1 and with svc-2.
    gh.visible = _repos(gh, 0, 2)
    await _send(gh, _event(gh, "created", new, _repos(gh, 0, 2), sender=gh.n + 2))
    assert gh.queued[-1].payload_json["args"] == [new]
    await ingestion.sync_installation_repos({}, new)

    [again] = await _workspaces(gh)  # one workspace, not a second empty one
    assert again.id == ws.id and again.status == WorkspaceStatus.ACTIVE
    assert again.trial_ends_at == trial_end  # a reinstall doesn't buy a new trial
    async with AsyncSessionLocal() as db:
        active = {r.full_name: r.is_active
                  for r in (await db.execute(select(Repo).where(Repo.workspace_id == ws.id))).scalars()}
        roles = {u.github_id: u.role for u in (await db.execute(select(User).where(User.workspace_id == ws.id))).scalars()}
    assert active == {f"{gh.login}/svc-0": True, f"{gh.login}/svc-1": False, f"{gh.login}/svc-2": True}
    assert roles == {gh.n: UserRole.OWNER, gh.n + 2: UserRole.WORKSPACE_ADMIN}

    # No stale access: the old installation reaches nothing.
    assert await _event_repo(gh, old) is None
    assert (await _event_repo(gh, new)).workspace_id == ws.id
    assert await ingestion.sync_installation_repos({}, old) == {"created": 0}


async def test_reinstall_does_not_lift_an_operator_suspension(gh):
    await _send(gh, _event(gh, "created", gh.n, _repos(gh, 0)))
    await _send(gh, _event(gh, "deleted", gh.n))
    [ws] = await _workspaces(gh)
    async with AsyncSessionLocal() as db:
        await record_audit(db, actor="op@example.com", action="admin.workspace_updated", entity_type="workspace",
                           entity_id=str(ws.id), workspace_id=ws.id,
                           before={"status": "active"}, after={"status": "suspended"})
        await db.commit()
    await _send(gh, _event(gh, "created", gh.n + 1, _repos(gh, 0)))
    by_id = {w.id: w for w in await _workspaces(gh)}
    assert by_id[ws.id].status == WorkspaceStatus.SUSPENDED
    assert by_id[ws.id].github_installation_id == gh.n


async def test_reinstall_after_erasure_starts_fresh(gh):
    """Same installation ID, repos and installer: nothing erased comes back."""
    body = _event(gh, "created", gh.n, _repos(gh, 0))
    await _send(gh, body)
    [erased] = await _workspaces(gh)
    async with AsyncSessionLocal() as db:
        await erase_workspace_data(db, workspace_id=erased.id, actor="test")
    await _send(gh, body)
    [fresh] = await _workspaces(gh)
    assert fresh.id != erased.id and fresh.status == WorkspaceStatus.ACTIVE
    assert (await _event_repo(gh, gh.n)).workspace_id == fresh.id
    async with AsyncSessionLocal() as db:
        old = await db.get(Workspace, erased.id)
        assert old.status == WorkspaceStatus.CANCELED and old.github_installation_id == -gh.n
        assert (await db.execute(select(User).where(User.workspace_id == erased.id))).first() is None


async def test_same_repo_in_two_workspaces_routes_by_installation(gh):
    """Was MultipleResultsFound, so every push to the repo failed."""
    async with AsyncSessionLocal() as db:
        made = [Workspace(name=gh.login, account_login=gh.login, github_installation_id=gh.n + i) for i in range(2)]
        db.add_all(made)
        await db.flush()
        db.add_all([Repo(workspace_id=w.id, github_repo_id=gh.n * 10, full_name=f"{gh.login}/svc-0") for w in made])
        await db.commit()
    for i, w in enumerate(made):
        assert (await _event_repo(gh, gh.n + i)).workspace_id == w.id


async def test_racing_discovery_of_300_repos_respects_the_cap(gh):
    from datetime import datetime, timezone
    async with AsyncSessionLocal() as db:
        ws = Workspace(name=gh.login, account_login=gh.login, github_installation_id=gh.n,
                       import_confirmed_at=datetime.now(timezone.utc))
        db.add(ws)
        await db.commit()
    gh.visible = [{"id": gh.n * 1000 + i, "full_name": f"{gh.login}/r-{i}"} for i in range(300)]
    results = await asyncio.gather(*(ingestion.sync_installation_repos({}, gh.n) for _ in range(4)))
    assert sorted(r["created"] for r in results) == [0, 0, 0, 300]
    backfilled = {e.payload_json["args"][0] for e in gh.queued if e.job_name == "backfill_repo_history"}
    assert len(backfilled) == get_settings().trial_max_repos


async def test_rate_limit_still_applies_when_redis_is_down(monkeypatch):
    class Down:
        async def incr(self, _key):
            raise ConnectionError("redis down")

    monkeypatch.setattr(rate_limit, "_client", lambda: Down())
    monkeypatch.setattr(rate_limit, "_local_windows", {})
    clock = [100.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock[0])
    for _ in range(3):
        await rate_limit.enforce_rate_limit(key="login:a", max_attempts=3, window_seconds=60)
    with pytest.raises(HTTPException) as exc:
        await rate_limit.enforce_rate_limit(key="login:a", max_attempts=3, window_seconds=60)
    assert exc.value.status_code == 429
    await rate_limit.enforce_rate_limit(key="login:b", max_attempts=3, window_seconds=60)  # other callers unaffected
    clock[0] += 61
    await rate_limit.enforce_rate_limit(key="login:a", max_attempts=3, window_seconds=60)  # window over


async def test_github_ids_above_32_bits_are_stored(gh):
    """GitHub IDs pass 2^31; a 32-bit column failed the whole webhook."""
    from app.db.models import Deployment, PullRequestReview
    big = 2**31 + gh.n
    body = _event(gh, "created", big, [{"id": big, "full_name": f"{gh.login}/svc-0"}], sender=big)
    await _send(gh, body)
    assert (await _event_repo(gh, big)).github_repo_id == big
    for column in (PullRequestReview.github_review_id, Deployment.github_deployment_id):
        async with AsyncSessionLocal() as db:
            assert (await db.execute(select(column).where(column == big))).first() is None  # binds as 64-bit
