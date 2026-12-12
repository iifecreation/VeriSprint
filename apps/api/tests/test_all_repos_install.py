"""R05: an "All repositories" GitHub App install. The webhook carries no repo
list, so discovery must be queued and must find every repo the install sees,
without importing anything before the admin confirms (VS-01)."""
from sqlalchemy import delete, select, update

from app.db.models import AuditLogEntry, OutboxEvent, Repo, User, Workspace
from app.db.session import AsyncSessionLocal
from app.routers import github_app
from app.workers import ingestion

from conftest import unique_int


async def test_all_repositories_install_queues_discovery_and_finds_every_repo(monkeypatch):
    n = unique_int()
    login = f"allrepos-{n}"
    queued: list[OutboxEvent] = []

    async def capture(_db, events):
        queued.extend(events)

    monkeypatch.setattr(github_app, "flush_outbox_events", capture)
    monkeypatch.setattr(ingestion, "flush_outbox_events", capture)
    visible = [{"id": n * 10 + i, "full_name": f"{login}/svc-{i}"} for i in range(4)]
    monkeypatch.setattr(ingestion, "list_installation_repos", lambda installation_id: visible)
    body = {"action": "created", "installation": {"id": n, "account": {"login": login}, "repository_selection": "all"},
            "sender": {"id": n, "login": f"{login}-admin"}}
    try:
        async with AsyncSessionLocal() as db:
            await github_app._handle_installation_created(db, body)
        async with AsyncSessionLocal() as db:
            ws = (await db.execute(select(Workspace).where(Workspace.github_installation_id == n))).scalar_one()
            assert (await db.execute(select(Repo).where(Repo.workspace_id == ws.id))).first() is None
        assert [(e.job_name, e.payload_json["args"]) for e in queued] == [("sync_installation_repos", [n])]

        queued.clear()
        result = await ingestion.sync_installation_repos({}, n)
        assert result == {"created": 4, "backfills": 0}  # nothing imported until the admin confirms
        assert queued == []
        async with AsyncSessionLocal() as db:
            names = sorted(r.full_name for r in (await db.execute(select(Repo).where(Repo.workspace_id == ws.id))).scalars())
        assert names == sorted(v["full_name"] for v in visible)
    finally:
        async with AsyncSessionLocal() as db:
            ws_id = (await db.execute(select(Workspace.id).where(Workspace.github_installation_id == n))).scalar()
            if ws_id:
                await db.execute(delete(Repo).where(Repo.workspace_id == ws_id))
                await db.execute(delete(AuditLogEntry).where(AuditLogEntry.workspace_id == ws_id))
                await db.execute(update(Workspace).where(Workspace.id == ws_id).values(installed_by_user_id=None))
                await db.execute(delete(User).where(User.workspace_id == ws_id))
                await db.execute(delete(Workspace).where(Workspace.id == ws_id))
            await db.execute(delete(OutboxEvent).where(OutboxEvent.job_name == "sync_installation_repos"))
            await db.commit()
