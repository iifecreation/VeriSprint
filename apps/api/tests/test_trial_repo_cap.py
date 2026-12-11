"""Trial repo cap holds on an "All repositories" install (acceptance R08).

Before the fix, sync_installation_repos decided the plan per repo inside the
insert loop. Rows from one transaction share created_at, so each new repo
briefly ranked "first" and every repo got a paid backfill. The cap must be
decided once, over all rows, and agree with repo_within_plan.
"""
from datetime import datetime, timezone

import pytest
from sqlalchemy import delete, select

from app.config import get_settings
from app.db.models import OutboxEvent, Repo, Workspace, WorkspacePlanTier
from app.db.session import AsyncSessionLocal
from app.workers import ingestion

from conftest import unique_int


@pytest.mark.parametrize("plan", [WorkspacePlanTier.FREE, WorkspacePlanTier.TEAM])
async def test_install_of_many_repos_backfills_only_plan_allowance(monkeypatch, plan):
    n = unique_int()
    async with AsyncSessionLocal() as db:
        ws = Workspace(name=f"cap-{n}", account_login=f"cap-{n}", github_installation_id=n, plan_tier=plan,
                       import_confirmed_at=datetime.now(timezone.utc))  # imports need confirmation (VS-01)
        db.add(ws)
        await db.commit()
        ws_id = ws.id

    visible = [{"id": n * 10 + i, "full_name": f"cap-org/repo-{i}-{n}"} for i in range(5)]
    monkeypatch.setattr(ingestion, "list_installation_repos", lambda installation_id: visible)
    events: list[OutboxEvent] = []

    async def capture(db, evs):  # don't dispatch to Redis; just record
        events.extend(evs)

    monkeypatch.setattr(ingestion, "flush_outbox_events", capture)

    try:
        result = await ingestion.sync_installation_repos({}, n)
        assert result["created"] == 5
        expected = get_settings().trial_max_repos if plan == WorkspacePlanTier.FREE else 5
        assert result["backfills"] == expected
        queued = {e.payload_json["args"][0] for e in events if e.job_name == "backfill_repo_history"}

        async with AsyncSessionLocal() as db:
            repos = (await db.execute(select(Repo).where(Repo.workspace_id == ws_id))).scalars().all()
            allowed = {str(r.id) for r in repos if await ingestion.repo_within_plan(db, r)}
        # The repos that got a backfill are exactly the ones the plan allows.
        assert queued == allowed and len(allowed) == expected

        # Re-running discovery (webhook redelivery) queues nothing new for
        # repos outside the plan.
        events.clear()
        again = await ingestion.sync_installation_repos({}, n)
        assert again["created"] == 0
        assert {e.payload_json["args"][0] for e in events} <= allowed
    finally:
        async with AsyncSessionLocal() as db:
            ids = [e.id for e in events]
            repo_ids = [str(r) for r in (await db.execute(select(Repo.id).where(Repo.workspace_id == ws_id))).scalars()]
            for e in (await db.execute(select(OutboxEvent).where(OutboxEvent.job_name == "backfill_repo_history"))).scalars():
                if e.id in ids or (e.payload_json.get("args") or [None])[0] in repo_ids:
                    await db.delete(e)
            await db.execute(delete(Repo).where(Repo.workspace_id == ws_id))
            await db.execute(delete(Workspace).where(Workspace.id == ws_id))
            await db.commit()
