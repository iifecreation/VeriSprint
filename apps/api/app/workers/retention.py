"""
Data retention cleanup and full workspace erasure (Privacy Policy Section 7).

- `erase_workspace_data`: deletes a workspace's raw diff blobs, repositories,
  commits, PR snapshots, evidence items, tickets, scores, reports, SSO/integration
  configs, and users, while retaining financial/audit compliance metadata with
  user/repo FKs nulled.
- `run_retention_cleanup`: scheduled daily job that purges resolved contact
  messages older than 24 months and stale expired auth/webhook/outbox records.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, cast
from uuid import UUID

from sqlalchemy import CursorResult, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.db.models import (
    AIToolSubscription,
    AssuranceProject,
    AuditLogEntry,
    ChatQuery,
    ClientPortalLink,
    CodeLineFingerprint,
    Commit,
    ConfidenceScore,
    ContactMessage,
    Deployment,
    ErrorEvent,
    EvidenceItem,
    Integration,
    Milestone,
    OutboxEvent,
    PrCheckRun,
    PricingPlan,
    PullRequest,
    PullRequestReview,
    PullRequestSnapshot,
    PulseSurvey,
    PulseSurveyResponse,
    ReconciliationFlag,
    RefreshToken,
    Repo,
    ReportDocument,
    Service,
    Sprint,
    StandupUpdate,
    Team,
    TeamGoal,
    Ticket,
    TicketStatusChange,
    User,
    WebhookEvent,
    WorkingAgreement,
    Workspace,
    WorkspaceSSOConfig,
    WorkspaceStatus,
)
from app.db.session import AsyncSessionLocal
from app.integrations.object_storage import delete_raw_diff

logger = logging.getLogger(__name__)

CONTACT_RETENTION_DAYS = 730  # 24 months after resolution (Privacy Policy Section 7)
AUTH_TOKEN_RETENTION_DAYS = 30
OPERATIONAL_LOG_RETENTION_DAYS = 90

# Tables whose rows outlive an erasure: the audit trail, billing records and
# bare numbers. Every other table with a workspace_id must be empty for the
# workspace afterwards (enforced by tests/test_erasure_complete.py).
KEPT_AFTER_ERASURE = frozenset({"audit_log_entries", "subscriptions", "usage_ledger", "system_metrics"})


async def erase_workspace_data(
    db: AsyncSession, *, workspace_id: UUID, actor: str
) -> dict[str, int]:
    """Erase operational repository/code/user data for `workspace_id`."""
    workspace = await db.get(Workspace, workspace_id)
    if workspace is None:
        raise ValueError(f"Workspace {workspace_id} not found")

    repo_ids = list(
        (await db.execute(select(Repo.id).where(Repo.workspace_id == workspace_id))).scalars().all()
    )
    user_ids = list(
        (await db.execute(select(User.id).where(User.workspace_id == workspace_id))).scalars().all()
    )

    diff_keys: list[str] = []
    commit_ids: list[UUID] = []
    snapshot_ids: list[UUID] = []
    pr_ids: list[UUID] = []
    ticket_ids: list[UUID] = []

    if repo_ids:
        commit_rows = (
            await db.execute(select(Commit.id, Commit.raw_diff_object_key).where(Commit.repo_id.in_(repo_ids)))
        ).all()
        commit_ids = [row[0] for row in commit_rows]
        diff_keys.extend(row[1] for row in commit_rows if row[1])

        snap_rows = (
            await db.execute(
                select(PullRequestSnapshot.id, PullRequestSnapshot.raw_diff_object_key).where(
                    PullRequestSnapshot.repo_id.in_(repo_ids)
                )
            )
        ).all()
        snapshot_ids = [row[0] for row in snap_rows]
        diff_keys.extend(row[1] for row in snap_rows if row[1])

        pr_ids = list(
            (await db.execute(select(PullRequest.id).where(PullRequest.repo_id.in_(repo_ids)))).scalars().all()
        )
        ticket_ids = list(
            (await db.execute(select(Ticket.id).where(Ticket.repo_id.in_(repo_ids)))).scalars().all()
        )

    evidence_deleted = 0
    if commit_ids or snapshot_ids:
        conds = []
        if commit_ids:
            conds.append(EvidenceItem.commit_id.in_(commit_ids))
        if snapshot_ids:
            conds.append(EvidenceItem.pull_request_snapshot_id.in_(snapshot_ids))
        ev_res = cast(CursorResult[Any], await db.execute(delete(EvidenceItem).where(or_(*conds))))
        evidence_deleted = ev_res.rowcount or 0

    if repo_ids:
        await db.execute(delete(CodeLineFingerprint).where(CodeLineFingerprint.repo_id.in_(repo_ids)))

    if ticket_ids or repo_ids:
        flag_conds = []
        if ticket_ids:
            flag_conds.append(ReconciliationFlag.ticket_id.in_(ticket_ids))
        if repo_ids:
            flag_conds.append(ReconciliationFlag.repo_id.in_(repo_ids))
        await db.execute(delete(ReconciliationFlag).where(or_(*flag_conds)))

    if ticket_ids:
        await db.execute(delete(ConfidenceScore).where(ConfidenceScore.ticket_id.in_(ticket_ids)))
        await db.execute(delete(TicketStatusChange).where(TicketStatusChange.ticket_id.in_(ticket_ids)))

    if repo_ids:
        await db.execute(delete(Ticket).where(Ticket.repo_id.in_(repo_ids)))
    if pr_ids:
        await db.execute(delete(PullRequestReview).where(PullRequestReview.pull_request_id.in_(pr_ids)))
    if repo_ids:
        await db.execute(delete(PullRequestSnapshot).where(PullRequestSnapshot.repo_id.in_(repo_ids)))
        await db.execute(delete(Commit).where(Commit.repo_id.in_(repo_ids)))
        await db.execute(delete(PullRequest).where(PullRequest.repo_id.in_(repo_ids)))
        await db.execute(delete(Deployment).where(Deployment.repo_id.in_(repo_ids)))
        await db.execute(delete(StandupUpdate).where(StandupUpdate.repo_id.in_(repo_ids)))
        await db.execute(delete(ChatQuery).where(ChatQuery.repo_id.in_(repo_ids)))
        await db.execute(delete(Sprint).where(Sprint.repo_id.in_(repo_ids)))

    await db.execute(delete(ClientPortalLink).where(ClientPortalLink.workspace_id == workspace_id))
    # VeriSprint 2.0 data. Milestones go before the reports their checks cite;
    # deleting a milestone or a project cascades to everything under it
    # (submissions, checks, events, client access; requirements, baselines,
    # verifications, findings, history, snapshots, runs, alerts).
    await db.execute(delete(Milestone).where(Milestone.workspace_id == workspace_id))
    await db.execute(delete(PrCheckRun).where(PrCheckRun.workspace_id == workspace_id))
    from app.db.models import (
        RuntimeJob,
        RuntimeJobArtifact,
        RuntimeTestTarget,
        VerdictReview,
        VerificationShadowResult,
    )
    await db.execute(delete(VerdictReview).where(VerdictReview.workspace_id == workspace_id))
    await db.execute(delete(VerificationShadowResult).where(VerificationShadowResult.workspace_id == workspace_id))
    # Runtime runner (ADR-0009): artifact blobs, then jobs (cascading to
    # artifacts rows and the execution log), then confirmed test targets.
    from app.runtime_runner.artifacts import get_artifact_store
    store = get_artifact_store()
    for key in (await db.execute(select(RuntimeJobArtifact.storage_key)
                                 .where(RuntimeJobArtifact.workspace_id == workspace_id))).scalars().all():
        try:
            store.delete(key)
        except Exception:  # noqa: BLE001 - best effort, like raw diffs; the rows still go
            logger.warning("Could not delete runtime artifact blob during erasure")
    await db.execute(delete(RuntimeJob).where(RuntimeJob.workspace_id == workspace_id))
    await db.execute(delete(RuntimeTestTarget).where(RuntimeTestTarget.workspace_id == workspace_id))
    await db.execute(delete(AssuranceProject).where(AssuranceProject.workspace_id == workspace_id))
    # Error messages can quote customer content.
    await db.execute(delete(ErrorEvent).where(ErrorEvent.workspace_id == workspace_id))
    if repo_ids:
        await db.execute(delete(ReportDocument).where(ReportDocument.repo_id.in_(repo_ids)))

    goal_conds = [TeamGoal.workspace_id == workspace_id]
    if repo_ids:
        goal_conds.append(TeamGoal.repo_id.in_(repo_ids))
    await db.execute(update(TeamGoal).where(or_(*goal_conds)).values(parent_goal_id=None))
    await db.execute(delete(TeamGoal).where(or_(*goal_conds)))

    wa_conds = [WorkingAgreement.workspace_id == workspace_id]
    if repo_ids:
        wa_conds.append(WorkingAgreement.repo_id.in_(repo_ids))
    await db.execute(delete(WorkingAgreement).where(or_(*wa_conds)))

    survey_ids = list(
        (await db.execute(select(PulseSurvey.id).where(PulseSurvey.workspace_id == workspace_id))).scalars().all()
    )
    if survey_ids or user_ids:
        resp_conds = []
        if survey_ids:
            resp_conds.append(PulseSurveyResponse.survey_id.in_(survey_ids))
        if user_ids:
            resp_conds.append(PulseSurveyResponse.user_id.in_(user_ids))
        await db.execute(delete(PulseSurveyResponse).where(or_(*resp_conds)))
    await db.execute(delete(PulseSurvey).where(PulseSurvey.workspace_id == workspace_id))

    await db.execute(delete(Integration).where(Integration.workspace_id == workspace_id))
    await db.execute(delete(WorkspaceSSOConfig).where(WorkspaceSSOConfig.workspace_id == workspace_id))
    await db.execute(delete(AIToolSubscription).where(AIToolSubscription.workspace_id == workspace_id))
    await db.execute(delete(Team).where(Team.workspace_id == workspace_id))

    if repo_ids:
        await db.execute(update(Repo).where(Repo.id.in_(repo_ids)).values(service_id=None))
    await db.execute(delete(Service).where(Service.workspace_id == workspace_id))

    if repo_ids:
        await db.execute(update(AuditLogEntry).where(AuditLogEntry.repo_id.in_(repo_ids)).values(repo_id=None))
    if user_ids:
        await db.execute(
            update(AuditLogEntry).where(AuditLogEntry.actor_user_id.in_(user_ids)).values(actor_user_id=None)
        )
        await db.execute(
            update(ContactMessage).where(ContactMessage.resolved_by_user_id.in_(user_ids)).values(resolved_by_user_id=None)
        )
        await db.execute(
            update(PricingPlan).where(PricingPlan.updated_by_user_id.in_(user_ids)).values(updated_by_user_id=None)
        )
        await db.execute(
            delete(RefreshToken).where(RefreshToken.subject_type == "user", RefreshToken.subject_id.in_(user_ids))
        )

    workspace.installed_by_user_id = None
    workspace.status = WorkspaceStatus.CANCELED
    workspace.name = "[erased]"
    # Release the GitHub identity: with the real installation id still
    # attached, reinstalling the app would find this erased row and silently
    # do nothing. Negating keeps the column unique and non-null.
    workspace.account_login = "[erased]"
    if workspace.github_installation_id and workspace.github_installation_id > 0:
        workspace.github_installation_id = -workspace.github_installation_id
    workspace.logo_url = None
    workspace.mcp_token_hash = None
    await db.flush()

    if user_ids:
        await db.execute(delete(User).where(User.id.in_(user_ids)))
    if repo_ids:
        await db.execute(delete(Repo).where(Repo.id.in_(repo_ids)))

    await record_audit(
        db,
        actor=actor,
        workspace_id=workspace.id,
        action="workspace.erased",
        entity_type="workspace",
        entity_id=str(workspace.id),
        after={
            "repos_deleted": len(repo_ids),
            "users_deleted": len(user_ids),
            "evidence_items_deleted": evidence_deleted,
            "diffs_deleted": len(diff_keys),
        },
    )
    await db.commit()

    deleted_blobs = 0
    for key in diff_keys:
        try:
            await asyncio.to_thread(delete_raw_diff, key)
            deleted_blobs += 1
        except Exception:
            logger.warning("Failed to delete diff blob %s during workspace %s erasure", key, workspace_id, exc_info=True)

    return {
        "repos_deleted": len(repo_ids),
        "users_deleted": len(user_ids),
        "evidence_items_deleted": evidence_deleted,
        "diffs_deleted": deleted_blobs,
    }


async def run_retention_cleanup(ctx=None) -> dict[str, int]:
    """Scheduled retention job enforcing documented retention windows."""
    now = datetime.now(timezone.utc)
    contact_cutoff = now - timedelta(days=CONTACT_RETENTION_DAYS)
    auth_cutoff = now - timedelta(days=AUTH_TOKEN_RETENTION_DAYS)
    ops_cutoff = now - timedelta(days=OPERATIONAL_LOG_RETENTION_DAYS)

    async with AsyncSessionLocal() as db:
        contact_res = cast(
            CursorResult[Any],
            await db.execute(
                delete(ContactMessage).where(
                    ContactMessage.resolved_at.is_not(None),
                    ContactMessage.resolved_at < contact_cutoff,
                )
            ),
        )
        token_res = cast(
            CursorResult[Any],
            await db.execute(
                delete(RefreshToken).where(
                    or_(
                        RefreshToken.expires_at < auth_cutoff,
                        RefreshToken.revoked_at < auth_cutoff,
                    )
                )
            ),
        )
        outbox_res = cast(
            CursorResult[Any],
            await db.execute(
                delete(OutboxEvent).where(
                    OutboxEvent.status == "dispatched",
                    OutboxEvent.dispatched_at.is_not(None),
                    OutboxEvent.dispatched_at < ops_cutoff,
                )
            ),
        )
        webhook_res = cast(
            CursorResult[Any],
            await db.execute(
                delete(WebhookEvent).where(
                    WebhookEvent.status == "processed",
                    WebhookEvent.processed_at.is_not(None),
                    WebhookEvent.processed_at < ops_cutoff,
                )
            ),
        )
        await db.commit()

    return {
        "contact_messages_deleted": contact_res.rowcount or 0,
        "refresh_tokens_deleted": token_res.rowcount or 0,
        "outbox_events_deleted": outbox_res.rowcount or 0,
        "webhook_events_deleted": webhook_res.rowcount or 0,
    }
