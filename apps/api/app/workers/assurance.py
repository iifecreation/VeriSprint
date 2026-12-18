"""
Continuous Assurance Push Re-Verification Worker:
Automatically re-verifies every AssuranceProject on a repository whenever a
GitHub push webhook ingests new commits. Re-runs requirement verification and
static diff scanning, records a `push_webhook` AssuranceSnapshot, computes the
regression diff against the previous snapshot, and logs compute cost — while
respecting each workspace's monthly plan audit budget.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime
from uuid import UUID

import httpx
from fastapi import HTTPException
from sqlalchemy import delete, or_, select

from app.assurance import count_unanalysed
from app.audit import record_audit
from app.continuous import claim_run, reconcile_findings, record_alerts
from app.cost_accounting import (
    estimate_audit_cost_usd,
    open_audit_budget,
)
from app.db.models import (
    AssuranceAlert,
    AssuranceAuditRun,
    AssuranceFinding,
    AssuranceProject,
    AssuranceSnapshot,
    Commit,
    EvidenceItem,
    Integration,
    ProjectRequirement,
    PullRequest,
    PullRequestReview,
    PullRequestSnapshot,
    Repo,
    RequirementVerification,
    Ticket,
    UsageLedgerEntry,
    Workspace,
)
from app.db.session import AsyncSessionLocal
from app.integrations.slack_client import post_digest
from app.queue.outbox import flush_outbox_events
from app.regression_diff import RegressionDiffReport, compute_regression_diff, finding_fingerprint
from app.runtime_auditor import StagingUrlError, validate_staging_url
from app.static_auditor import compute_readiness_status, run_static_repository_audit
from app.verification.contract import CONTRACT_VERSION, ENFORCEMENT
from app.verification.contract import coverage as contract_coverage
from app.verification.engine_select import EngineRunner
from app.verification.pilot import queue_shadow

logger = logging.getLogger(__name__)


async def _dispatch_regression_alerts(
    db,
    repo: Repo,
    project: AssuranceProject,
    diff: RegressionDiffReport,
    coverage_pct: float,
    alert_details: list[str] | None = None,
) -> list[str]:
    """Send Slack channel and/or SSRF-validated webhook alerts when a push introduces regressions.
    `alert_details` are the alert items not sent before (see app/continuous.py)."""
    sent_via: list[str] = []
    details = alert_details or []
    text = (
        f"🚨 *VeriSprint Assurance Regression* — `{repo.full_name}` ({project.name})\n"
        f"{diff.summary}\n"
        + "".join(f"• {d}\n" for d in details[:10])
        + f"Readiness: `{diff.previous_readiness}` → `{diff.current_readiness}` · "
        f"Coverage: `{coverage_pct}%` ({diff.coverage_delta_pct:+.1f}%)"
    )

    if repo.slack_channel_id:
        try:
            await post_digest(repo.slack_channel_id, text)
            sent_via.append(f"slack:{repo.slack_channel_id}")
        except Exception as exc:  # noqa: BLE001
            logger.debug("Skipping Slack regression alert for %s: %s", repo.full_name, exc)

    integrations = list(
        (
            await db.execute(
                select(Integration).where(
                    Integration.workspace_id == project.workspace_id,
                    Integration.status == "connected",
                    Integration.provider.in_(["webhook", "slack"]),
                )
            )
        )
        .scalars()
        .all()
    )
    payload = {
        "event": "assurance.regression_detected",
        "text": text,
        "repo_full_name": repo.full_name,
        "project_id": str(project.id),
        "project_name": project.name,
        "previous_readiness": diff.previous_readiness,
        "current_readiness": diff.current_readiness,
        "coverage_pct": coverage_pct,
        "coverage_delta_pct": diff.coverage_delta_pct,
        "contract_version": CONTRACT_VERSION,
        "enforcement": ENFORCEMENT,
        "regressed_requirements": [
            {"key": r.key, "previous_status": r.previous_status, "current_status": r.current_status}
            for r in diff.regressed_requirements
        ],
        "new_findings": diff.new_findings,
        "alerts": details,
        "summary": diff.summary,
    }
    for integ in integrations:
        raw_url = str((integ.config_json or {}).get("webhook_url") or "").strip()
        if not raw_url:
            continue
        try:
            safe_url = validate_staging_url(raw_url)
        except StagingUrlError as exc:
            logger.warning("Blocked unsafe webhook URL on integration %s: %s", integ.id, exc)
            continue
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(6.0)) as client:
                resp = await client.post(safe_url, json=payload)
                if resp.status_code < 400:
                    sent_via.append(f"webhook:{integ.provider}")
        except httpx.HTTPError as exc:
            logger.debug("Webhook regression delivery failed for %s: %s", integ.id, exc)

    return sent_via


async def reverify_repo_assurance_projects(ctx: object, repo_id: str, revision: str | None = None) -> dict[str, int]:
    """arq job: re-verify all AssuranceProjects for `repo_id` after a push webhook.

    Idempotent per (project, revision) via the usage ledger (A11): a duplicate
    delivery or a restarted job re-verifies nothing and charges nothing.
    Alerts are deduplicated (A20) and sent only after the results commit."""
    started_all = time.monotonic()
    async with AsyncSessionLocal() as db:
        repo = await db.get(Repo, UUID(repo_id))
        if repo is None or not repo.is_active:
            return {"projects_checked": 0, "regressions_detected": 0, "skipped_budget": 0}

        projects = list(
            (
                await db.execute(
                    select(AssuranceProject)
                    .where(AssuranceProject.repo_id == repo.id)
                    .order_by(AssuranceProject.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        if not projects:
            return {"projects_checked": 0, "regressions_detected": 0, "skipped_budget": 0}

        workspace = await db.get(Workspace, repo.workspace_id)
        try:
            limits, meter = await open_audit_budget(db, workspace)
        except HTTPException:
            return {"projects_checked": 0, "regressions_detected": 0, "skipped_budget": len(projects)}

        commits = list(
            (
                await db.execute(
                    select(Commit)
                    .where(Commit.repo_id == repo.id)
                    .order_by(Commit.committed_at.desc())
                    .limit(limits.max_commits_per_audit)
                )
            )
            .scalars()
            .all()
        )
        tickets = list((await db.execute(select(Ticket).where(Ticket.repo_id == repo.id))).scalars().all())
        evidence_items = list(
            (
                await db.execute(
                    select(EvidenceItem)
                    .outerjoin(Commit, EvidenceItem.commit_id == Commit.id)
                    .outerjoin(PullRequestSnapshot, EvidenceItem.pull_request_snapshot_id == PullRequestSnapshot.id)
                    .where(or_(Commit.repo_id == repo.id, PullRequestSnapshot.repo_id == repo.id))
                )
            )
            .scalars()
            .all()
        )
        merged_prs = list(
            (
                await db.execute(
                    select(PullRequest)
                    .where(
                        PullRequest.repo_id == repo.id,
                        or_(PullRequest.state == "merged", PullRequest.merged_at.is_not(None)),
                    )
                    .order_by(PullRequest.merged_at.desc().nullslast())
                )
            )
            .scalars()
            .all()
        )
        reviewed_pr_ids: set[UUID] = set()
        if merged_prs:
            reviewed_pr_ids = set(
                (
                    await db.execute(
                        select(PullRequestReview.pull_request_id).where(
                            PullRequestReview.pull_request_id.in_([pr.id for pr in merged_prs])
                        )
                    )
                )
                .scalars()
                .all()
            )

        static_findings = await asyncio.to_thread(     # downloads stored diffs; keep the worker's loop free
            run_static_repository_audit,
            commits[: limits.max_diffs_per_audit],
            evidence_items,
            merged_prs,
            reviewed_pr_ids,
        )
        diffs_scanned = sum(1 for c in commits[: limits.max_diffs_per_audit] if c.raw_diff_object_key)
        revision = (revision or (commits[0].sha if commits else "") or "none")[:64]

        skipped_duplicate = 0
        stored: list[RequirementVerification] = []
        pending_alerts: list[tuple[AssuranceProject, RegressionDiffReport, float, list[AssuranceAlert]]] = []
        runner = EngineRunner.for_repo(getattr(workspace, "github_installation_id", None), repo.full_name)
        runner.limit_ai(meter.ai, meter.left_usd)
        await runner.attach_runtime_evidence(db, workspace_id=repo.workspace_id, repo_id=repo.id, commits=commits)
        projects_checked = 0
        regressions_detected = 0
        alerts_sent = 0

        skipped_budget = 0
        for project in projects:
            # A18: a project is the unit of work, so a re-verify never leaves a
            # project half-updated; once the budget is spent the rest are skipped.
            if not meter.can_start_item():
                skipped_budget += 1
                continue
            ledger_key = f"push_reverify:{project.id}:{revision}"
            if not await claim_run(db, workspace_id=project.workspace_id, key=ledger_key, kind="push_reverify",
                                   project_id=project.id, revision=revision):
                skipped_duplicate += 1
                continue
            proj_started = time.monotonic()
            ai_before = meter.ai.copy()
            prev_snap = (
                await db.execute(
                    select(AssuranceSnapshot)
                    .where(AssuranceSnapshot.project_id == project.id)
                    .order_by(AssuranceSnapshot.created_at.desc(), AssuranceSnapshot.id.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()

            # 1. Re-verify all requirements
            reqs = list(
                (
                    await db.execute(
                        select(ProjectRequirement)
                        .where(ProjectRequirement.project_id == project.id, ProjectRequirement.retired_at.is_(None))
                        .order_by(ProjectRequirement.created_at.asc(), ProjectRequirement.key.asc())
                    )
                )
                .scalars()
                .all()
            )
            req_statuses: dict[str, str] = {}
            verified_count = 0
            partial_count = 0
            missing_count = 0
            prior_findings = list((await db.execute(
                select(AssuranceFinding).where(AssuranceFinding.project_id == project.id))).scalars().all())
            for req in reqs:
                engine_out = await runner.verify(req, commits, evidence_items, tickets, prior_findings,
                                                 unanalysed_commits=count_unanalysed(commits))
                outcome = engine_out.result
                primary_row = RequirementVerification(
                    requirement_id=req.id,
                    status=outcome.status,
                    confidence_band=outcome.confidence_band,
                    score=outcome.score,
                    method=outcome.method,
                    rationale=outcome.rationale,
                    evidence_item_ids=outcome.evidence_item_ids,
                    matched_files=outcome.matched_files,
                    gaps=outcome.gaps,
                    engine_version=engine_out.engine_version,
                    verdict_details_json=engine_out.details,
                )
                db.add(primary_row)
                stored.append(primary_row)
                req_statuses[req.key] = outcome.status
                if outcome.status == "verified":
                    verified_count += 1
                elif outcome.status == "partial":
                    partial_count += 1
                elif outcome.status == "missing":
                    missing_count += 1

            coverage_pct = contract_coverage(req_statuses.values()).coverage_pct

            # 2. Refresh static_scan findings (preserving any runtime_probe findings)
            await db.execute(
                delete(AssuranceFinding).where(
                    AssuranceFinding.project_id == project.id,
                    AssuranceFinding.method == "static_scan",
                )
            )
            await db.flush()

            for f in static_findings:
                db.add(
                    AssuranceFinding(
                        project_id=project.id,
                        repo_id=project.repo_id,
                        severity=f.severity,
                        category=f.category,
                        title=f.title,
                        description=f.description,
                        file_path=f.file_path,
                        evidence_ref=f.evidence_ref,
                        method=f.method,
                        recommendation=f.recommendation,
                    )
                )

            project.last_audited_at = datetime.now(UTC)
            await db.flush()

            all_findings = list(
                (await db.execute(select(AssuranceFinding).where(AssuranceFinding.project_id == project.id)))
                .scalars()
                .all()
            )
            readiness = compute_readiness_status(
                all_findings,
                has_been_audited=True,
                has_runtime_audit=project.last_runtime_audited_at is not None,
            )

            new_snap = AssuranceSnapshot(
                project_id=project.id,
                repo_id=project.repo_id,
                trigger="push_webhook",
                readiness_status=readiness,
                coverage_pct=coverage_pct,
                verified_count=verified_count,
                partial_count=partial_count,
                missing_count=missing_count,
                critical_findings=sum(1 for f in all_findings if f.severity == "critical"),
                high_findings=sum(1 for f in all_findings if f.severity == "high"),
                medium_findings=sum(1 for f in all_findings if f.severity == "medium"),
                requirement_statuses_json=req_statuses,
                finding_keys_json=[
                    finding_fingerprint(f.severity, f.category, f.file_path, f.title) for f in all_findings
                ],
            )
            db.add(new_snap)

            diff = compute_regression_diff(prev_snap, new_snap)
            changes = await reconcile_findings(db, project.id, all_findings, revision)
            items = changes.alert_items(revision)
            items += [(f"{project.id}:req:{r.key}:{r.current_status}:{revision}", "requirement_regressed",
                       f"{r.key} went from {r.previous_status} to {r.current_status}") for r in diff.regressed_requirements]
            if diff.readiness_regressed:
                items.append((f"{project.id}:readiness:{diff.current_readiness}:{revision}", "readiness_regressed",
                              f"Readiness dropped from {diff.previous_readiness} to {diff.current_readiness}"))
            fresh = await record_alerts(db, project.id, items, revision)
            if diff.has_regression:
                regressions_detected += 1
            # The first run sets the baseline: its items are recorded (so they never
            # alert later) but not sent.
            if fresh and prev_snap is not None:
                pending_alerts.append((project, diff, coverage_pct, fresh))
            sent_via: list[str] = []

            duration_ms = max(1, int((time.monotonic() - proj_started) * 1000))
            ai = meter.ai.since(ai_before)
            run_cost = estimate_audit_cost_usd(duration_ms=duration_ms, llm_cost_usd=ai.usd)
            db.add(
                AssuranceAuditRun(
                    project_id=project.id,
                    workspace_id=project.workspace_id,
                    repo_id=project.repo_id,
                    run_type="push_reverify",
                    duration_ms=duration_ms,
                    commits_scanned=len(commits),
                    diffs_scanned=diffs_scanned,
                    llm_input_tokens=ai.input_tokens,
                    llm_output_tokens=ai.output_tokens,
                    estimated_cost_usd=run_cost,
                )
            )
            await record_audit(
                db,
                actor="system:push_webhook",
                action=(
                    "assurance.push_regression_detected" if diff.has_regression else "assurance.push_reverified"
                ),
                entity_type="assurance_project",
                entity_id=str(project.id),
                workspace_id=project.workspace_id,
                repo_id=project.repo_id,
                after={
                    "readiness_status": readiness,
                    "coverage_pct": coverage_pct,
                    "has_regression": diff.has_regression,
                    "summary": diff.summary,
                    "sent_via": sent_via,
                    "revision": revision,
                    "findings_opened": len(changes.opened),
                    "findings_reopened": len(changes.reopened),
                    "findings_resolved": len(changes.resolved),
                    "new_alert_items": len(fresh),
                    "total_elapsed_ms": int((time.monotonic() - started_all) * 1000),
                },
            )
            ledger = (await db.execute(select(UsageLedgerEntry).where(
                UsageLedgerEntry.idempotency_key == ledger_key))).scalar_one()
            ledger.cost_usd = run_cost
            projects_checked += 1
            meter.item_done()

        if skipped_budget:
            logger.warning("push re-verify for repo %s stopped for budget: %s project(s) skipped: %s",
                           repo.id, skipped_budget, meter.stopped_reason)
        shadow_events = await queue_shadow(db, repo.workspace_id, stored, commits)
        await db.commit()
        await flush_outbox_events(db, shadow_events)

        # Side effects only after the results (and alert ledger) are committed.
        for project, diff, coverage_pct, fresh in pending_alerts:
            sent_via = await _dispatch_regression_alerts(db, repo, project, diff, coverage_pct,
                                                         [a.detail for a in fresh])
            alerts_sent += len(sent_via)
            now = datetime.now(UTC)
            for a in fresh:
                a.delivered_via = sent_via
                a.delivered_at = now if sent_via else None
        if pending_alerts:
            await db.commit()
        return {
            "projects_checked": projects_checked,
            "regressions_detected": regressions_detected,
            "alerts_sent": alerts_sent,
            "skipped_budget": skipped_budget,
            "skipped_duplicate": skipped_duplicate,
        }
