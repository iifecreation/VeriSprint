"""
Ticket synchronization worker jobs for Jira and Linear.

Reads encrypted per-workspace `Integration` credentials when present (falling
back to global env vars), upserts `Ticket` rows scoped to `repo_id`, logs
`TicketStatusChange` transitions for Value Stream metrics, and schedules
`reconcile_ticket` via the transactional outbox after commit.
"""
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.auth.secrets_crypto import decrypt_config_secrets
from app.db.models import Integration, IntegrationStatus, Repo, Ticket, TicketStatusChange
from app.db.session import AsyncSessionLocal
from app.integrations.jira_client import fetch_jira_issues
from app.integrations.linear_client import fetch_linear_issues
from app.queue.outbox import flush_outbox_events, queue_job


async def _load_provider_config(db: AsyncSession, *, workspace_id: UUID, provider: str) -> dict:
    result = await db.execute(
        select(Integration).where(
            Integration.workspace_id == workspace_id,
            Integration.provider == provider,
            Integration.status == IntegrationStatus.CONNECTED,
        )
    )
    integration = result.scalar_one_or_none()
    if integration is None or not integration.config_json:
        return {}
    return decrypt_config_secrets(integration.config_json)


async def sync_repo_tickets(
    db: AsyncSession,
    *,
    repo_id: UUID,
    provider: Literal["jira", "linear"],
    project_key: str | None = None,
    actor: str = "system",
) -> dict[str, int]:
    repo = await db.get(Repo, repo_id)
    if repo is None:
        raise ValueError(f"Repo {repo_id} not found")

    cfg = await _load_provider_config(db, workspace_id=repo.workspace_id, provider=provider)
    if provider == "jira":
        resolved_project = project_key or cfg.get("project_key")
        if not resolved_project:
            raise ValueError("Jira sync requires project_key")
        remote_issues = await fetch_jira_issues(
            resolved_project,
            base_url=cfg.get("base_url"),
            api_token=cfg.get("api_token"),
            email=cfg.get("email"),
        )
    else:
        remote_issues = await fetch_linear_issues(
            api_key=cfg.get("api_key"),
            team_key=project_key or cfg.get("team_key"),
        )

    existing_rows = (await db.execute(select(Ticket).where(Ticket.repo_id == repo.id))).scalars().all()
    existing_by_key = {t.key: t for t in existing_rows}

    created = 0
    updated = 0
    outbox_events = []

    for item in remote_issues:
        key = item["key"]
        existing = existing_by_key.get(key)
        if existing is None:
            ticket = Ticket(
                repo_id=repo.id,
                key=key,
                title=item["title"],
                description=item.get("description"),
                status=item["status"],
                assignee_github_login=item.get("assignee_github_login"),
                source=provider,
            )
            db.add(ticket)
            await db.flush()
            existing_by_key[key] = ticket
            created += 1
            outbox_events.append(queue_job(db, "compute_confidence", str(ticket.id)))
            outbox_events.append(queue_job(db, "reconcile_ticket", str(ticket.id)))
        else:
            changed = False
            if existing.title != item["title"]:
                existing.title = item["title"]
                changed = True
            if item.get("description") is not None and existing.description != item.get("description"):
                existing.description = item.get("description")
                changed = True
            if existing.status != item["status"]:
                db.add(
                    TicketStatusChange(
                        ticket_id=existing.id,
                        from_status=existing.status,
                        to_status=item["status"],
                    )
                )
                existing.status = item["status"]
                changed = True
                outbox_events.append(queue_job(db, "compute_confidence", str(existing.id)))
                outbox_events.append(queue_job(db, "reconcile_ticket", str(existing.id)))
            if existing.source == "manual":
                existing.source = provider
            if changed:
                updated += 1

    await record_audit(
        db,
        actor=actor,
        action="tickets.synced",
        entity_type="repo",
        entity_id=str(repo.id),
        repo_id=repo.id,
        workspace_id=repo.workspace_id,
        after={"provider": provider, "created": created, "updated": updated, "total": len(remote_issues)},
    )
    await db.commit()
    await flush_outbox_events(db, outbox_events)

    return {"created": created, "updated": updated, "total": len(remote_issues)}


async def sync_jira_tickets(ctx, repo_id: str, project_key: str) -> dict[str, int]:
    async with AsyncSessionLocal() as db:
        return await sync_repo_tickets(db, repo_id=UUID(repo_id), provider="jira", project_key=project_key)


async def sync_linear_tickets(ctx, repo_id: str, team_key: str | None = None) -> dict[str, int]:
    async with AsyncSessionLocal() as db:
        return await sync_repo_tickets(db, repo_id=UUID(repo_id), provider="linear", project_key=team_key)
