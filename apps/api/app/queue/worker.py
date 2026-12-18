"""
arq worker entrypoint. Run with:  arq app.queue.worker.WorkerSettings
Redis-backed locally; swap RedisSettings for a managed Redis (e.g. ElastiCache)
in production, or move to SQS + a different consumer if preferred (see brief).

Every job is wrapped with `capture_worker_errors` (spec Section 7) so a
failure lands a real `ErrorEvent` for the Super-Admin Dashboard without any
individual job needing to remember to do that itself — arq's own
retry/max_tries behavior is unaffected since the exception still propagates.
"""
from typing import Any, cast

from arq import cron
from arq.worker import func
from arq.connections import RedisSettings

from app.config import get_settings, validate_production_settings, validate_public_urls
from app.observability import capture_worker_errors, init_sentry
from app.queue.outbox import sweep_pending_outbox
from app.runtime_runner.limits import GRACE_SECONDS, MAX_LIMITS
from app.runtime_runner.orchestrator import reap_runtime_jobs, run_runtime_job
from app.verification.pilot import run_shadow_verifications
from app.workers.analysis import analyze_commit, analyze_pull_request_snapshot
from app.workers.anomaly import detect_activity_anomalies
from app.workers.assurance import reverify_repo_assurance_projects
from app.workers.blockers import detect_blockers
from app.workers.code_provenance import classify_code_provenance
from app.workers.confidence import compute_confidence
from app.workers.digest import send_daily_digest
from app.workers.drift import detect_ticket_drift
from app.workers.goal_alerts import check_goal_breaches
from app.workers.ingestion import (
    backfill_repo_history,
    ingest_deployment_status,
    ingest_pull_request,
    ingest_pull_request_review,
    ingest_push,
    sync_installation_repos,
)
from app.workers.metrics import collect_system_metrics
from app.workers.orphans import detect_orphan_commits
from app.workers.pr_policy import apply_pr_policy
from app.workers.reconciliation import reconcile_ticket
from app.workers.reports import (
    generate_client_portal_report,
    generate_custom_report,
    generate_investor_update,
    generate_onboarding_doc,
    generate_sprint_rollup,
)
from app.workers.retention import run_retention_cleanup
from app.workers.scheduler import run_daily_maintenance
from app.workers.standup import generate_standup
from app.workers.ticket_sync import sync_jira_tickets, sync_linear_tickets

settings = get_settings()
validate_production_settings(settings)
validate_public_urls(settings)

if settings.sentry_dsn:
    init_sentry(dsn=settings.sentry_dsn, environment=settings.env)


class WorkerSettings:
    functions = [
        capture_worker_errors("ingestion")(ingest_push),
        capture_worker_errors("ingestion")(sync_installation_repos),
        capture_worker_errors("ingestion")(backfill_repo_history),
        capture_worker_errors("ingestion")(ingest_pull_request),
        capture_worker_errors("ingestion")(ingest_pull_request_review),
        capture_worker_errors("ingestion")(ingest_deployment_status),
        capture_worker_errors("github_write")(apply_pr_policy),
        capture_worker_errors("llm")(analyze_commit),
        capture_worker_errors("llm")(analyze_pull_request_snapshot),
        capture_worker_errors("ingestion")(classify_code_provenance),
        capture_worker_errors("llm")(compute_confidence),
        capture_worker_errors("reconciliation")(reconcile_ticket),
        capture_worker_errors("llm")(generate_standup),
        capture_worker_errors("llm")(detect_ticket_drift),
        capture_worker_errors("ingestion")(detect_orphan_commits),
        capture_worker_errors("analytics")(detect_activity_anomalies),
        capture_worker_errors("analytics")(detect_blockers),
        capture_worker_errors("analytics")(check_goal_breaches),
        capture_worker_errors("llm")(generate_sprint_rollup),
        capture_worker_errors("llm")(generate_investor_update),
        capture_worker_errors("llm")(generate_client_portal_report),
        capture_worker_errors("llm")(generate_onboarding_doc),
        capture_worker_errors("analytics")(generate_custom_report),
        capture_worker_errors("email")(send_daily_digest),
        capture_worker_errors("scheduler")(run_retention_cleanup),
        capture_worker_errors("ingestion")(sync_jira_tickets),
        capture_worker_errors("ingestion")(sync_linear_tickets),
        capture_worker_errors("assurance")(reverify_repo_assurance_projects),
        # ADR-0015: the engine v3 pilot. Does nothing unless switched on for the workspace.
        func(cast(Any, capture_worker_errors("pilot")(run_shadow_verifications)), timeout=900, max_tries=2),
        # ADR-0009: only talks to the separate runner fleet; never executes customer code here.
        # One try: a retry would dispatch a second VM, and the reaper cleans up after a crash.
        func(cast(Any, capture_worker_errors("runtime_runner")(run_runtime_job)),
             timeout=MAX_LIMITS.wall_clock_seconds + 3 * GRACE_SECONDS, max_tries=1),
    ]
    # Runs once a day (07:00 UTC) and fans out orphan-detection, anomaly
    # nudges, and the previous day's digest to every active repo. See
    # app/workers/scheduler.py — nothing here fabricates a schedule per repo,
    # it just dispatches the same real per-repo jobs the API can also trigger manually.
    cron_jobs = [
        cron(cast(Any, capture_worker_errors("scheduler")(run_daily_maintenance)), hour=7, minute=0),
        # Every 5 minutes — frequent enough for the Super-Admin system-health
        # panel to show a real trend line, not just a daily point.
        cron(cast(Any, capture_worker_errors("metrics")(collect_system_metrics)), minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}),
        cron(cast(Any, capture_worker_errors("scheduler")(sweep_pending_outbox)), second=0),
        # Finalise runtime jobs a crashed worker abandoned; retry unconfirmed teardowns.
        cron(cast(Any, capture_worker_errors("runtime_runner")(reap_runtime_jobs)), second=30),
    ]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_jobs = 10
