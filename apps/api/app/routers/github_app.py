"""
GitHub App install flow + webhook receiver (Step 1-2).

Mostly read-only: Contents (read), Metadata (read), Pull requests (read),
Deployments (read — Git Efficiency Metrics' CFR/MTTR, see app/metrics.py; a
repo that never uses GitHub Deployments just never sends these events, and
those metrics stay null rather than guessed). Phase 4 (PR Workflow
Automation — app/pr_policy.py, app/workers/pr_policy.py) adds two write
scopes: Pull requests (write — review requests, approvals) and Issues
(write — labels, which PRs share with issues in GitHub's API); every write
capability stays behind its own FeatureFlag, default off, regardless of the
App's own permission grant. The App's webhook subscriptions need
`pull_request_review` and `deployment_status` added alongside
`push`/`pull_request`/`installation*` for CFR/MTTR/Pickup/Review Time to
populate — `pull_request` already covers PR Workflow Automation, no new
subscription needed there. This file handles the events, it doesn't
register the subscription or permission itself (that's a GitHub App
settings change). Webhook events enqueue ingestion jobs rather than doing
the fetch inline, so we ack GitHub fast and let the worker do the I/O.

A new GitHub App installation creates a new Workspace (spec Section 11) —
one tenant per installed account/org.
"""
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.config import get_settings, is_production_like
from app.db.models import Repo, User, UserRole, WebhookEvent, Workspace, WorkspaceStatus
from app.db.session import get_db
from app.queue.outbox import flush_outbox_events, queue_job

router = APIRouter(prefix="/github", tags=["github-app"])
settings = get_settings()


def _verify_signature(payload: bytes, signature_header: str | None) -> None:
    if not settings.github_webhook_secret:
        if not is_production_like(settings.env):
            # Explicit opt-out only in local dev/test when no secret is configured yet.
            return
        raise HTTPException(status_code=503, detail="GITHUB_WEBHOOK_SECRET is not configured")
    if not signature_header:
        raise HTTPException(status_code=401, detail="Missing X-Hub-Signature-256")
    expected = "sha256=" + hmac.new(
        settings.github_webhook_secret.encode(), payload, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, signature_header):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")


@router.post("/webhook")
async def github_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    payload = await request.body()
    _verify_signature(payload, request.headers.get("X-Hub-Signature-256"))
    event = request.headers.get("X-GitHub-Event", "")
    delivery_id = request.headers.get("X-GitHub-Delivery")
    body = json.loads(payload)

    inbox_row: WebhookEvent | None = None
    if delivery_id:
        await db.execute(
            pg_insert(WebhookEvent)
            .values(
                provider="github",
                event_id=delivery_id,
                event_type=event,
                payload=body,
                status="received",
                attempts=1,
            )
            .on_conflict_do_nothing(index_elements=["provider", "event_id"])
        )
        inbox_row = (
            await db.execute(
                select(WebhookEvent)
                .where(WebhookEvent.provider == "github", WebhookEvent.event_id == delivery_id)
                .with_for_update()
            )
        ).scalar_one()
        if inbox_row.status == "processed":
            await db.commit()
            return {"ok": True, "duplicate": True}

    outbox_events = []
    if event == "installation" and body.get("action") == "created":
        await _handle_installation_created(db, body)
    elif event == "installation" and body.get("action") == "deleted":
        await _handle_installation_deleted(db, body)
    elif event == "installation" and body.get("action") in ("suspend", "unsuspend"):
        await _handle_installation_suspend_toggle(db, body)
    elif event == "installation_repositories":
        await _handle_installation_repositories(db, body)
    elif event == "push":
        outbox_events.append(queue_job(db, "ingest_push", body))
    elif event == "pull_request":
        outbox_events.append(queue_job(db, "ingest_pull_request", body))
        outbox_events.append(queue_job(db, "apply_pr_policy", body))
    elif event == "pull_request_review":
        outbox_events.append(queue_job(db, "ingest_pull_request_review", body))
    elif event == "deployment_status":
        outbox_events.append(queue_job(db, "ingest_deployment_status", body))

    if inbox_row is not None:
        inbox_row.status = "processed"
        inbox_row.processed_at = datetime.now(timezone.utc)
        inbox_row.last_error = None

    await db.commit()
    await flush_outbox_events(db, outbox_events)

    return {"ok": True}


async def _handle_installation_created(db: AsyncSession, body: dict) -> None:
    installation = body["installation"]
    result = await db.execute(
        select(Workspace).where(Workspace.github_installation_id == installation["id"])
    )
    if result.scalar_one_or_none() is not None:
        return

    account_login = installation["account"]["login"]
    workspace = Workspace(
        name=account_login,
        github_installation_id=installation["id"],
        account_login=account_login,
        trial_ends_at=datetime.now(timezone.utc) + timedelta(days=settings.trial_days),
    )
    db.add(workspace)
    await db.flush()  # populate workspace.id (client-side uuid4 default) for the FK below

    # The webhook's top-level `sender` is whoever clicked "Install" — link them
    # as the workspace's first WORKSPACE_ADMIN so RBAC has an owner from minute
    # one, without waiting on a separate GitHub OAuth login round trip.
    sender = body.get("sender") or {}
    installer_github_id = sender.get("id")
    if installer_github_id:
        installer_result = await db.execute(select(User).where(User.github_id == installer_github_id))
        installer = installer_result.scalar_one_or_none()
        if installer is None:
            installer = User(
                github_id=installer_github_id,
                github_login=sender.get("login"),
                avatar_url=sender.get("avatar_url"),
                role=UserRole.OWNER,  # the installer owns the new workspace
                workspace_id=workspace.id,
            )
            db.add(installer)
        elif installer.workspace_id is None:
            installer.workspace_id = workspace.id
            installer.role = UserRole.OWNER
        await db.flush()
        workspace.installed_by_user_id = installer.id

    # The `installation.created` payload includes the repo list directly
    # when `repository_selection` is "selected" (verified live: GitHub does
    # NOT reliably follow up with a separate `installation_repositories`
    # event in this case — only `_handle_installation_repositories` below
    # handles that event, for when repos are added/removed *after* install).
    # An "all repositories" installation has no `repositories` key here at
    # all; those repos are only visible via the installation access token,
    # not the webhook — out of scope until Repos are actually connected
    # through the dashboard's own repo picker.
    repositories = body.get("repositories") or []
    if repositories:
        existing_ids = {
            gh_id for (gh_id,) in (
                await db.execute(select(Repo.github_repo_id).where(Repo.workspace_id == workspace.id))
            ).all()
        }
        for repo in repositories:
            if repo["id"] in existing_ids:
                continue
            db.add(Repo(workspace_id=workspace.id, github_repo_id=repo["id"], full_name=repo["full_name"]))

    await record_audit(
        db, actor=sender.get("login", "github-webhook"), workspace_id=workspace.id,
        action="integration.github_app_connected", entity_type="workspace", entity_id=str(workspace.id),
        after={
            "account_login": account_login, "github_installation_id": installation["id"],
            "repositories": [r["full_name"] for r in repositories],
        },
    )
    # Discover repos (an "All repositories" install lists none here) and
    # import recent history so the workspace isn't empty until the next push.
    sync_event = queue_job(db, "sync_installation_repos", installation["id"])
    await db.commit()
    await flush_outbox_events(db, [sync_event])


async def _handle_installation_deleted(db: AsyncSession, body: dict) -> None:
    """GitHub App uninstalled — we lose repo access entirely. Suspend the
    workspace (not delete it) so its history/reports/audit trail survive a
    reinstall, per the append-only audit trail guarantee."""
    installation = body["installation"]
    result = await db.execute(select(Workspace).where(Workspace.github_installation_id == installation["id"]))
    workspace = result.scalar_one_or_none()
    if workspace is None:
        return

    before = {"status": workspace.status.value}
    workspace.status = WorkspaceStatus.SUSPENDED
    repos_result = await db.execute(select(Repo).where(Repo.workspace_id == workspace.id))
    for repo in repos_result.scalars().all():
        repo.is_active = False

    sender = body.get("sender") or {}
    await record_audit(
        db, actor=sender.get("login", "github-webhook"), workspace_id=workspace.id,
        action="integration.github_app_disconnected", entity_type="workspace", entity_id=str(workspace.id),
        before=before, after={"status": workspace.status.value},
    )
    await db.commit()


async def _handle_installation_suspend_toggle(db: AsyncSession, body: dict) -> None:
    installation = body["installation"]
    result = await db.execute(select(Workspace).where(Workspace.github_installation_id == installation["id"]))
    workspace = result.scalar_one_or_none()
    if workspace is None:
        return

    before = {"status": workspace.status.value}
    workspace.status = (
        WorkspaceStatus.SUSPENDED if body.get("action") == "suspend" else WorkspaceStatus.ACTIVE
    )
    sender = body.get("sender") or {}
    await record_audit(
        db, actor=sender.get("login", "github-webhook"), workspace_id=workspace.id,
        action=f"integration.github_app_{body.get('action')}ed", entity_type="workspace", entity_id=str(workspace.id),
        before=before, after={"status": workspace.status.value},
    )
    await db.commit()


async def _handle_installation_repositories(db: AsyncSession, body: dict) -> None:
    result = await db.execute(
        select(Workspace).where(Workspace.github_installation_id == body["installation"]["id"])
    )
    workspace = result.scalar_one_or_none()
    if workspace is None:
        return

    sender = body.get("sender") or {}
    added = body.get("repositories_added", [])
    for repo in added:
        db.add(
            Repo(
                workspace_id=workspace.id,
                github_repo_id=repo["id"],
                full_name=repo["full_name"],
            )
        )
    sync_events = []
    if added:
        await record_audit(
            db, actor=sender.get("login", "github-webhook"), workspace_id=workspace.id,
            action="integration.repos_added", entity_type="workspace", entity_id=str(workspace.id),
            after={"full_names": [r["full_name"] for r in added]},
        )
        # Newly added repos get their recent history imported too.
        sync_events.append(queue_job(db, "sync_installation_repos", body["installation"]["id"]))

    removed = body.get("repositories_removed", [])
    if removed:
        removed_github_ids = {r["id"] for r in removed}
        existing_result = await db.execute(
            select(Repo).where(Repo.workspace_id == workspace.id, Repo.github_repo_id.in_(removed_github_ids))
        )
        removed_full_names = []
        for repo in existing_result.scalars().all():
            repo.is_active = False
            removed_full_names.append(repo.full_name)
        if removed_full_names:
            await record_audit(
                db, actor=sender.get("login", "github-webhook"), workspace_id=workspace.id,
                action="integration.repos_removed", entity_type="workspace", entity_id=str(workspace.id),
                after={"full_names": removed_full_names},
            )

    await db.commit()
    await flush_outbox_events(db, sync_events)


@router.get("/install")
async def install_redirect() -> RedirectResponse:
    """The marketing site's "Connect a repo" buttons link straight to this
    URL as a plain `<a href>` — it has to issue a real HTTP redirect (not a
    JSON body describing where to go) or clicking through does nothing but
    show raw JSON instead of landing on GitHub's install screen. Uses the
    App's URL *slug* (GITHUB_APP_SLUG), not GITHUB_APP_ID — those are two
    different values; the numeric ID doesn't work in this URL."""
    if not settings.github_app_slug:
        # No app configured in this environment (local dev without a real
        # GitHub App yet) — send people somewhere that explains why, instead
        # of a broken/blank github.com URL with an empty app slug.
        return RedirectResponse(f"{settings.web_base_url}/login")
    return RedirectResponse(f"https://github.com/apps/{settings.github_app_slug}/installations/new")
