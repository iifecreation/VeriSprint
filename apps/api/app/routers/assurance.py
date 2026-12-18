"""
Phase 2 & 3a Software Delivery Assurance router:
  - Create/list/inspect AssuranceProjects bound to a connected Repo.
  - Extract editable requirements from PRDs/READMEs/specs or add/edit/delete individually.
  - Run deterministic static-evidence verification across all project requirements,
    returning honest coverage metrics, matched files, confidence bands, and explicit gaps.
  - Run deterministic Static Application Audits over stored commit diffs, EvidenceItems,
    and merged PR review history, persisting concrete findings with file paths and fixes.
"""
import asyncio
import re
import time
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy import false as sa_false
from sqlalchemy.ext.asyncio import AsyncSession

from app import requirements_baseline as baselines
from app.assurance import (
    count_unanalysed,
)
from app.assurance_report import SCHEMA_VERSION, build_report_snapshot, input_hash, redact, render_markdown
from app.audit import record_audit
from app.auth import rbac_matrix
from app.auth.dependencies import ensure_workspace_access, get_internal_user, get_repo_for_user, require_role
from app.auth.rate_limit import enforce_rate_limit
from app.auth.security import hash_api_token
from app.billing_access import require_active_access, workspace_has_active_access
from app.continuous import claim_run, finding_key, reconcile_findings, record_alerts
from app.cost_accounting import (
    BudgetMeter,
    enforce_workspace_audit_budget,
    estimate_audit_cost_usd,
    get_monthly_workspace_usage,
    get_plan_audit_limits,
    open_audit_budget,
    remaining_budget_usd,
)
from app.db.models import (
    AssuranceAuditRun,
    AssuranceFinding,
    AssuranceProject,
    AssuranceSnapshot,
    Commit,
    EvidenceItem,
    FindingHistory,
    PrCheckRun,
    ProjectRequirement,
    PullRequest,
    PullRequestReview,
    PullRequestSnapshot,
    Repo,
    ReportDocument,
    ReportType,
    RequirementBaseline,
    RequirementVerification,
    Ticket,
    UsageLedgerEntry,
    User,
    Workspace,
    WorkspaceStatus,
)
from app.db.session import get_db
from app.pr_checks import find_run, mark_superseded, publish_state
from app.queue.outbox import flush_outbox_events
from app.regression_diff import compute_regression_diff, finding_fingerprint
from app.report_shares import create_share, report_meta
from app.runtime_auditor import StagingUrlError, run_runtime_staging_audit
from app.schemas import (
    AgentCheckOut,
    AgentCheckRequest,
    AgentClaimCheckResult,
    AssuranceAuditRunOut,
    AssuranceCostSummary,
    AssuranceCoverageSummary,
    AssuranceFindingCounts,
    AssuranceFindingOut,
    AssuranceProjectCreate,
    AssuranceProjectDetailOut,
    AssuranceProjectOut,
    AssuranceRegressionDiffOut,
    AssuranceReportOut,
    AssuranceReportRequest,
    AuditDimensionOut,
    BaselineCandidateUpdate,
    BaselineConfirm,
    BaselineConfirmOut,
    BaselineCreate,
    ExtractSpecRequest,
    ImportTicketsRequest,
    ImportTicketsResponse,
    MilestoneDecisionRequest,
    PrCheckRunOut,
    ReportVersionOut,
    RequirementBaselineOut,
    RequirementBaselineSummaryOut,
    RequirementCreate,
    RequirementDeltaOut,
    RequirementOut,
    RequirementUpdate,
    RequirementVerificationOut,
    RuntimeAuditRequest,
    VerificationHistoryPointOut,
)
from app.static_auditor import (
    ReadinessStatus,
    build_audit_dimensions_scorecard,
    compute_readiness_status,
    run_static_repository_audit,
    scan_unified_diff,
)
from app.verification.contract import coverage as contract_coverage
from app.verification.contract import latest_by_requirement
from app.verification.pilot import queue_shadow

router = APIRouter(prefix="/assurance", tags=["assurance"], dependencies=[Depends(require_active_access)])
agent_router = APIRouter(prefix="/assurance/agent", tags=["assurance-agent"])

# Agent/CI check limits (finding S2). Per workspace, fixed 60-second window.
AGENT_CHECK_RATE_LIMIT = 60
AGENT_CHECK_MAX_COMMITS = 500
AGENT_CHECK_MAX_TICKETS = 500
AGENT_CHECK_MAX_EVIDENCE = 2000


async def _load_project_for_user(db: AsyncSession, project_id: UUID, user: User) -> AssuranceProject:
    project = await db.get(AssuranceProject, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Assurance project not found")
    ensure_workspace_access(user, project.workspace_id)
    return project


async def _build_project_requirements(
    db: AsyncSession, project_id: UUID
) -> tuple[list[RequirementOut], AssuranceCoverageSummary]:
    req_rows = list(
        (
            await db.execute(
                select(ProjectRequirement)
                .where(ProjectRequirement.project_id == project_id, ProjectRequirement.retired_at.is_(None))
                .order_by(ProjectRequirement.created_at.asc(), ProjectRequirement.key.asc())
            )
        )
        .scalars()
        .all()
    )
    if not req_rows:
        return [], AssuranceCoverageSummary(
            total=0, verified=0, partial=0, missing=0, unverifiable=0, pending=0, coverage_pct=0.0
        )

    req_ids = [r.id for r in req_rows]
    ver_rows = list(
        (
            await db.execute(
                select(RequirementVerification)
                .where(RequirementVerification.requirement_id.in_(req_ids))
                .order_by(RequirementVerification.verified_at.desc())
            )
        )
        .scalars()
        .all()
    )
    latest_by_req: dict[UUID, RequirementVerification] = latest_by_requirement(ver_rows)
    out_reqs: list[RequirementOut] = []
    for r in req_rows:
        latest = latest_by_req.get(r.id)
        out_reqs.append(
            RequirementOut(
                id=r.id,
                project_id=r.project_id,
                key=r.key,
                title=r.title,
                description=r.description,
                category=r.category,
                priority=r.priority,
                source_ref=r.source_ref,
                acceptance_criteria=r.acceptance_criteria,
                source_excerpt=r.source_excerpt,
                baseline_id=r.baseline_id,
                created_at=r.created_at,
                updated_at=r.updated_at,
                latest_verification=RequirementVerificationOut.model_validate(latest) if latest else None,
            )
        )

    cov = contract_coverage(latest_by_req[r.id].status if r.id in latest_by_req else None for r in req_rows)
    counts = cov.counts
    return out_reqs, AssuranceCoverageSummary(
        total=cov.total,
        verified=counts["verified"],
        partial=counts["partial"],
        missing=counts["missing"],
        unverifiable=counts["unverifiable"],
        pending=counts["not_checked"],
        coverage_pct=cov.coverage_pct,
        contradicted=counts["contradicted"],
        inconclusive=counts["inconclusive"],
    )


_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


async def _build_project_findings(
    db: AsyncSession, project: AssuranceProject
) -> tuple[list[AssuranceFindingOut], AssuranceFindingCounts, ReadinessStatus]:
    rows = list(
        (
            await db.execute(
                select(AssuranceFinding)
                .where(AssuranceFinding.project_id == project.id)
                .order_by(AssuranceFinding.detected_at.desc())
            )
        )
        .scalars()
        .all()
    )
    rows.sort(key=lambda f: (_SEVERITY_RANK.get(f.severity, 9), f.category, f.file_path or ""))
    counts = AssuranceFindingCounts(
        total=len(rows),
        critical=sum(1 for r in rows if r.severity == "critical"),
        high=sum(1 for r in rows if r.severity == "high"),
        medium=sum(1 for r in rows if r.severity == "medium"),
        low=sum(1 for r in rows if r.severity == "low"),
    )
    readiness = compute_readiness_status(
        rows,
        has_been_audited=project.last_audited_at is not None,
        has_runtime_audit=project.last_runtime_audited_at is not None,
    )
    history = {h.fingerprint: h for h in (await db.execute(
        select(FindingHistory).where(FindingHistory.project_id == project.id))).scalars()}
    out = []
    for r in rows:
        h = history.get(finding_key(r.severity, r.category, r.file_path, r.title))
        item = AssuranceFindingOut.model_validate(r)
        if h is not None:
            item = item.model_copy(update={"first_seen_at": h.first_seen_at, "reopened_count": h.reopened_count})
        out.append(item)
    return out, counts, readiness


async def _build_project_cost_summary(
    db: AsyncSession, project: AssuranceProject
) -> AssuranceCostSummary:
    runs = list(
        (
            await db.execute(
                select(AssuranceAuditRun)
                .where(AssuranceAuditRun.project_id == project.id)
                .order_by(AssuranceAuditRun.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    workspace = await db.get(Workspace, project.workspace_id)
    limits = get_plan_audit_limits(workspace.plan_tier if workspace else None)
    monthly_runs_used, _ = await get_monthly_workspace_usage(db, project.workspace_id)
    return AssuranceCostSummary(
        total_runs=len(runs),
        total_duration_ms=sum(r.duration_ms for r in runs),
        total_llm_tokens=sum(r.llm_input_tokens + r.llm_output_tokens for r in runs),
        total_estimated_cost_usd=round(sum(r.estimated_cost_usd for r in runs), 6),
        last_run_cost_usd=round(runs[0].estimated_cost_usd, 6) if runs else None,
        plan_tier=limits.plan_tier,
        monthly_runs_used=monthly_runs_used,
        monthly_runs_limit=limits.max_monthly_audit_runs,
        monthly_cost_cap_usd=limits.monthly_cost_cap_usd,
    )


def _audit_clock() -> float:
    """Clock for run budget metering; a seam for tests."""
    return time.monotonic()


def _run_record(project: AssuranceProject, run_type: str, meter: BudgetMeter, *, planned: int,
                commits_scanned: int = 0, diffs_scanned: int = 0, skipped: list[str] | None = None) -> AssuranceAuditRun:
    """Reconciled usage for one run: what actually ran, not what was planned (A18)."""
    stopped = meter.stopped_reason is not None
    reason = meter.stopped_reason
    elapsed = meter.elapsed_ms()
    if stopped and skipped:
        reason = f"{reason} Not checked: {', '.join(skipped[:50])}."
    return AssuranceAuditRun(
        project_id=project.id, workspace_id=project.workspace_id, repo_id=project.repo_id, run_type=run_type,
        duration_ms=elapsed, commits_scanned=commits_scanned, diffs_scanned=diffs_scanned,
        bytes_scanned=meter.bytes_scanned, probes_executed=meter.probes,
        llm_input_tokens=meter.ai.input_tokens, llm_output_tokens=meter.ai.output_tokens,
        estimated_cost_usd=meter.spent_usd(elapsed), status="stopped_budget" if stopped else "completed",
        stop_reason=reason, items_planned=planned, items_completed=meter.items_done,
        budget_remaining_usd=round(meter.remaining_usd, 6),
    )


async def _sync_finding_history(db: AsyncSession, project: AssuranceProject) -> None:
    """Keep finding lifecycle (open/resolved/reopened, A20) current after a
    manual audit. Alert items are recorded as already shown in the app, so a
    later push doesn't alert about something the team just saw."""
    current = list((await db.execute(select(AssuranceFinding).where(
        AssuranceFinding.project_id == project.id))).scalars().all())
    changes = await reconcile_findings(db, project.id, current, None)
    for alert in await record_alerts(db, project.id, changes.alert_items(None), None):
        alert.delivered_via = ["in_app"]
        alert.delivered_at = datetime.now(UTC)


async def _record_project_snapshot(
    db: AsyncSession, project: AssuranceProject, trigger: str
) -> AssuranceSnapshot:
    reqs, coverage = await _build_project_requirements(db, project.id)
    findings, finding_counts, readiness = await _build_project_findings(db, project)
    snap = AssuranceSnapshot(
        project_id=project.id,
        repo_id=project.repo_id,
        trigger=trigger,
        readiness_status=readiness,
        coverage_pct=coverage.coverage_pct,
        verified_count=coverage.verified,
        partial_count=coverage.partial,
        missing_count=coverage.missing,
        critical_findings=finding_counts.critical,
        high_findings=finding_counts.high,
        medium_findings=finding_counts.medium,
        requirement_statuses_json={
            r.key: (r.latest_verification.status if r.latest_verification else "pending") for r in reqs
        },
        finding_keys_json=[
            finding_fingerprint(f.severity, f.category, f.file_path, f.title) for f in findings
        ],
    )
    db.add(snap)
    await db.flush()
    return snap


async def _build_latest_regression(
    db: AsyncSession, project_id: UUID
) -> AssuranceRegressionDiffOut | None:
    snaps = list(
        (
            await db.execute(
                select(AssuranceSnapshot)
                .where(AssuranceSnapshot.project_id == project_id)
                .order_by(AssuranceSnapshot.created_at.desc(), AssuranceSnapshot.id.desc())
                .limit(2)
            )
        )
        .scalars()
        .all()
    )
    if not snaps:
        return None
    current = snaps[0]
    previous = snaps[1] if len(snaps) > 1 else None
    report = compute_regression_diff(previous, current)
    return AssuranceRegressionDiffOut(
        has_previous_snapshot=report.has_previous_snapshot,
        has_regression=report.has_regression,
        readiness_regressed=report.readiness_regressed,
        previous_readiness=report.previous_readiness,
        current_readiness=report.current_readiness,
        coverage_delta_pct=report.coverage_delta_pct,
        regressed_requirements=[
            RequirementDeltaOut(
                key=d.key, previous_status=d.previous_status, current_status=d.current_status
            )
            for d in report.regressed_requirements
        ],
        improved_requirements=[
            RequirementDeltaOut(
                key=d.key, previous_status=d.previous_status, current_status=d.current_status
            )
            for d in report.improved_requirements
        ],
        new_findings=report.new_findings,
        resolved_findings=report.resolved_findings,
        summary=report.summary,
    )


async def _build_project_detail(db: AsyncSession, project: AssuranceProject) -> AssuranceProjectDetailOut:
    requirements, coverage = await _build_project_requirements(db, project.id)
    findings, finding_counts, readiness = await _build_project_findings(db, project)
    cost_summary = await _build_project_cost_summary(db, project)
    latest_regression = await _build_latest_regression(db, project.id)
    dimensions = build_audit_dimensions_scorecard(
        findings,
        has_static_audit=project.last_audited_at is not None,
        has_runtime_audit=project.last_runtime_audited_at is not None,
    )
    history_rows = list(
        (
            await db.execute(
                select(AssuranceSnapshot)
                .where(AssuranceSnapshot.project_id == project.id)
                .order_by(AssuranceSnapshot.created_at.desc(), AssuranceSnapshot.id.desc())
                .limit(10)
            )
        )
        .scalars()
        .all()
    )
    latest_run = (await db.execute(
        select(AssuranceAuditRun).where(AssuranceAuditRun.project_id == project.id)
        .order_by(AssuranceAuditRun.created_at.desc()).limit(1))).scalar_one_or_none()
    baseline_rows = (await db.execute(
        select(RequirementBaseline).where(RequirementBaseline.project_id == project.id)
        .order_by(RequirementBaseline.version.desc()).limit(20)
    )).scalars().all()
    return AssuranceProjectDetailOut(
        baselines=[RequirementBaselineSummaryOut.from_row(b) for b in baseline_rows],
        latest_run=AssuranceAuditRunOut.model_validate(latest_run) if latest_run else None,
        id=project.id,
        workspace_id=project.workspace_id,
        repo_id=project.repo_id,
        name=project.name,
        description=project.description,
        spec_markdown=project.spec_markdown,
        staging_url=project.staging_url,
        contractor_name=project.contractor_name,
        milestone_name=project.milestone_name,
        contract_value_usd=project.contract_value_usd,
        milestone_amount_usd=project.milestone_amount_usd,
        approval_status=project.approval_status,  # type: ignore[arg-type]
        approval_notes=project.approval_notes,
        approved_by_email=project.approved_by_email,
        approved_at=project.approved_at,
        last_audited_at=project.last_audited_at,
        last_runtime_audited_at=project.last_runtime_audited_at,
        readiness_status=readiness,
        finding_counts=finding_counts,
        created_at=project.created_at,
        updated_at=project.updated_at,
        coverage=coverage,
        requirements=requirements,
        findings=findings,
        cost_summary=cost_summary,
        latest_regression=latest_regression,
        audit_dimensions=[
            AuditDimensionOut(
                key=d.key,
                label=d.label,
                status=d.status,
                findings_count=d.findings_count,
                method=d.method,
                summary=d.summary,
            )
            for d in dimensions
        ],
        verification_history=[
            VerificationHistoryPointOut(
                id=s.id,
                trigger=s.trigger,
                readiness_status=s.readiness_status,
                coverage_pct=s.coverage_pct,
                verified_count=s.verified_count,
                partial_count=s.partial_count,
                missing_count=s.missing_count,
                critical_findings=s.critical_findings,
                high_findings=s.high_findings,
                medium_findings=s.medium_findings,
                created_at=s.created_at,
            )
            for s in history_rows
        ],
    )


async def _next_req_index(db: AsyncSession, project_id: UUID) -> int:
    keys = (
        await db.execute(select(ProjectRequirement.key).where(ProjectRequirement.project_id == project_id))
    ).scalars().all()
    max_num = 0
    for k in keys:
        if k.startswith("REQ-") and k[4:].isdigit():
            max_num = max(max_num, int(k[4:]))
    return max_num + 1


@router.get("/projects", response_model=list[AssuranceProjectOut])
async def list_assurance_projects(
    repo: Repo = Depends(get_repo_for_user),
    db: AsyncSession = Depends(get_db),
) -> list[AssuranceProjectOut]:
    rows = list(
        (
            await db.execute(
                select(AssuranceProject)
                .where(AssuranceProject.repo_id == repo.id)
                .order_by(AssuranceProject.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    results: list[AssuranceProjectOut] = []
    for proj in rows:
        _, coverage = await _build_project_requirements(db, proj.id)
        _, finding_counts, readiness = await _build_project_findings(db, proj)
        results.append(
            AssuranceProjectOut(
                id=proj.id,
                workspace_id=proj.workspace_id,
                repo_id=proj.repo_id,
                name=proj.name,
                description=proj.description,
                staging_url=proj.staging_url,
                contractor_name=proj.contractor_name,
                milestone_name=proj.milestone_name,
                contract_value_usd=proj.contract_value_usd,
                milestone_amount_usd=proj.milestone_amount_usd,
                approval_status=proj.approval_status,  # type: ignore[arg-type]
                approval_notes=proj.approval_notes,
                approved_by_email=proj.approved_by_email,
                approved_at=proj.approved_at,
                last_audited_at=proj.last_audited_at,
                last_runtime_audited_at=proj.last_runtime_audited_at,
                readiness_status=readiness,
                finding_counts=finding_counts,
                created_at=proj.created_at,
                updated_at=proj.updated_at,
                coverage=coverage,
            )
        )
    return results


@router.post("/projects", response_model=AssuranceProjectDetailOut, status_code=201)
async def create_assurance_project(
    payload: AssuranceProjectCreate,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> AssuranceProjectDetailOut:
    repo = await db.get(Repo, payload.repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")
    ensure_workspace_access(user, repo.workspace_id)

    project = AssuranceProject(
        workspace_id=repo.workspace_id,
        repo_id=repo.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        spec_markdown=payload.spec_markdown,
        staging_url=payload.staging_url.strip() if payload.staging_url else None,
        contractor_name=payload.contractor_name.strip() if payload.contractor_name else None,
        milestone_name=payload.milestone_name.strip() if payload.milestone_name else None,
        contract_value_usd=payload.contract_value_usd,
        milestone_amount_usd=payload.milestone_amount_usd,
        created_by_user_id=user.id,
    )
    db.add(project)
    await db.flush()

    extracted_count = 0
    if payload.auto_extract and payload.spec_markdown and payload.spec_markdown.strip():
        # Phase 3 (A01): extracted requirements are a draft baseline until a reviewer confirms them.
        try:
            draft = await baselines.create_draft(db, project, user, source_text=payload.spec_markdown,
                                                 source_name="Project spec")
            extracted_count = len(draft.requirements_json)
        except HTTPException as exc:
            if exc.status_code != 422:  # "no requirements found" leaves the project without a draft
                raise

    await record_audit(
        db,
        actor=user.email or user.github_login or str(user.id),
        action="assurance.project_created",
        entity_type="assurance_project",
        entity_id=str(project.id),
        workspace_id=repo.workspace_id,
        repo_id=repo.id,
        after={"name": project.name, "extracted_requirements": extracted_count},
    )
    await db.commit()
    await db.refresh(project)

    return await _build_project_detail(db, project)


@router.get("/projects/{project_id}", response_model=AssuranceProjectDetailOut)
async def get_assurance_project(
    project_id: UUID,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> AssuranceProjectDetailOut:
    project = await _load_project_for_user(db, project_id, user)
    return await _build_project_detail(db, project)


@router.post("/projects/{project_id}/extract", response_model=AssuranceProjectDetailOut)
async def extract_project_requirements(
    project_id: UUID,
    payload: ExtractSpecRequest,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> AssuranceProjectDetailOut:
    """Kept for existing clients: creates a new draft baseline from the spec.
    Live requirements change only when a reviewer confirms it."""
    project = await _load_project_for_user(db, project_id, user)
    draft = await baselines.create_draft(db, project, user, source_text=payload.spec_markdown, source_name="Project spec")
    await _audit_baseline(db, user, project, "assurance.baseline_created", draft)
    await db.commit()
    await db.refresh(project)
    return await _build_project_detail(db, project)


# --- Requirement baselines (Phase 3, VS-02, A01) ------------------------------

MIN_OVERRIDE_REASON = 20
_confirm_roles = require_role(*rbac_matrix.write_roles("milestone_decisions"))


async def _audit_baseline(db: AsyncSession, user: User, project: AssuranceProject, action: str,
                          baseline: RequirementBaseline, extra: dict | None = None) -> None:
    await record_audit(
        db, actor=user.email or user.github_login or str(user.id), action=action,
        entity_type="requirement_baseline", entity_id=str(baseline.id), workspace_id=project.workspace_id,
        repo_id=project.repo_id,
        after={"version": baseline.version, "status": baseline.status, "source_sha256": baseline.source_sha256,
               "requirements": len(baseline.requirements_json), **(extra or {})},
    )


async def _load_baseline_for_user(db: AsyncSession, baseline_id: UUID, user: User) -> tuple[RequirementBaseline, AssuranceProject]:
    baseline = await db.get(RequirementBaseline, baseline_id)
    if baseline is None:
        raise HTTPException(status_code=404, detail="Baseline not found")
    project = await _load_project_for_user(db, baseline.project_id, user)
    return baseline, project


@router.post("/projects/{project_id}/baselines", response_model=RequirementBaselineOut, status_code=201)
async def create_baseline(
    project_id: UUID, payload: BaselineCreate, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db),
) -> RequirementBaselineOut:
    """Upload a requirements source as a new draft version. The exact text and
    its SHA-256 are kept; candidates need review before confirmation."""
    project = await _load_project_for_user(db, project_id, user)
    draft = await baselines.create_draft(db, project, user, source_text=payload.source_text,
                                         source_kind=payload.source_kind, source_name=payload.source_name)
    await _audit_baseline(db, user, project, "assurance.baseline_created", draft)
    await db.commit()
    await db.refresh(draft)
    return RequirementBaselineOut.from_baseline(draft)


@router.get("/projects/{project_id}/baselines", response_model=list[RequirementBaselineSummaryOut])
async def list_baselines(
    project_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db),
) -> list[RequirementBaselineSummaryOut]:
    project = await _load_project_for_user(db, project_id, user)
    rows = (await db.execute(select(RequirementBaseline).where(RequirementBaseline.project_id == project.id)
                             .order_by(RequirementBaseline.version.desc()))).scalars().all()
    return [RequirementBaselineSummaryOut.from_row(b) for b in rows]


@router.get("/baselines/{baseline_id}", response_model=RequirementBaselineOut)
async def get_baseline(
    baseline_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db),
) -> RequirementBaselineOut:
    baseline, _ = await _load_baseline_for_user(db, baseline_id, user)
    return RequirementBaselineOut.from_baseline(baseline)


@router.patch("/baselines/{baseline_id}/requirements/{key}", response_model=RequirementBaselineOut)
async def edit_baseline_requirement(
    baseline_id: UUID, key: str, payload: BaselineCandidateUpdate,
    user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db),
) -> RequirementBaselineOut:
    baseline, _ = await _load_baseline_for_user(db, baseline_id, user)
    await db.execute(select(RequirementBaseline.id).where(RequirementBaseline.id == baseline.id).with_for_update())
    await db.refresh(baseline)
    baselines.edit_candidate(baseline, key, payload.model_dump(exclude={"lock_version"}), payload.lock_version)
    await db.commit()
    await db.refresh(baseline)
    return RequirementBaselineOut.from_baseline(baseline)


@router.delete("/baselines/{baseline_id}/requirements/{key}", response_model=RequirementBaselineOut)
async def remove_baseline_requirement(
    baseline_id: UUID, key: str, lock_version: int,
    user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db),
) -> RequirementBaselineOut:
    baseline, _ = await _load_baseline_for_user(db, baseline_id, user)
    await db.execute(select(RequirementBaseline.id).where(RequirementBaseline.id == baseline.id).with_for_update())
    await db.refresh(baseline)
    baselines.remove_candidate(baseline, key, lock_version)
    await db.commit()
    await db.refresh(baseline)
    return RequirementBaselineOut.from_baseline(baseline)


@router.post("/baselines/{baseline_id}/confirm", response_model=BaselineConfirmOut)
async def confirm_baseline(
    baseline_id: UUID, payload: BaselineConfirm, user: User = Depends(_confirm_roles), db: AsyncSession = Depends(get_db),
) -> BaselineConfirmOut:
    """Make a draft the project's live requirements (reviewers and admins only).
    Ambiguous candidates must be edited or listed in accept_as_written."""
    baseline, project = await _load_baseline_for_user(db, baseline_id, user)
    changes = await baselines.confirm(db, baseline, project, user, lock_version=payload.lock_version,
                                      accept_as_written=payload.accept_as_written)
    await _audit_baseline(db, user, project, "assurance.baseline_confirmed", baseline, {
        "accepted_as_written": sorted(r["key"] for r in baseline.requirements_json if r.get("accepted_ambiguity")),
        **{k: v for k, v in changes.items()}})
    await db.commit()
    await db.refresh(baseline)
    return BaselineConfirmOut(baseline=RequirementBaselineOut.from_baseline(baseline), **changes)


@router.post("/projects/{project_id}/requirements", response_model=RequirementOut, status_code=201)
async def add_requirement(
    project_id: UUID,
    payload: RequirementCreate,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> RequirementOut:
    project = await _load_project_for_user(db, project_id, user)
    next_idx = await _next_req_index(db, project.id)
    req = ProjectRequirement(
        project_id=project.id,
        key=f"REQ-{next_idx}",
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.strip() or "general",
        priority=payload.priority,
        source_ref=payload.source_ref,
    )
    req.content_hash = baselines.content_hash(req.title, req.description, [])
    db.add(req)
    await db.commit()
    await db.refresh(req)
    return RequirementOut(
        id=req.id,
        project_id=req.project_id,
        key=req.key,
        title=req.title,
        description=req.description,
        category=req.category,
        priority=req.priority,
        source_ref=req.source_ref,
        created_at=req.created_at,
        updated_at=req.updated_at,
        latest_verification=None,
    )


@router.patch("/requirements/{requirement_id}", response_model=RequirementOut)
async def update_requirement(
    requirement_id: UUID,
    payload: RequirementUpdate,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> RequirementOut:
    req = await db.get(ProjectRequirement, requirement_id)
    if req is None:
        raise HTTPException(status_code=404, detail="Requirement not found")
    await _load_project_for_user(db, req.project_id, user)

    before = baselines.content_hash(req.title, req.description, req.acceptance_criteria or [])
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(req, field, value.strip() if isinstance(value, str) else value)
    after = baselines.content_hash(req.title, req.description, req.acceptance_criteria or [])
    if after != before:
        req.content_hash = after
        had_results = (await db.execute(select(RequirementVerification.id).where(
            RequirementVerification.requirement_id == req.id).limit(1))).first()
        if had_results:
            db.add(RequirementVerification(
                requirement_id=req.id, status="not_assessed", confidence_band="low", score=0, method="requirement_edit",
                rationale="The requirement was edited; earlier results no longer apply."))
        await record_audit(db, actor=user.email or user.github_login or str(user.id), action="assurance.requirement_edited",
                           entity_type="project_requirement", entity_id=str(req.id), workspace_id=req.workspace_id,
                           after={"key": req.key, "content_hash": after})

    await db.commit()
    await db.refresh(req)
    latest = (
        await db.execute(
            select(RequirementVerification)
            .where(RequirementVerification.requirement_id == req.id)
            .order_by(RequirementVerification.verified_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return RequirementOut(
        id=req.id,
        project_id=req.project_id,
        key=req.key,
        title=req.title,
        description=req.description,
        category=req.category,
        priority=req.priority,
        source_ref=req.source_ref,
        created_at=req.created_at,
        updated_at=req.updated_at,
        latest_verification=RequirementVerificationOut.model_validate(latest) if latest else None,
    )


@router.delete("/requirements/{requirement_id}", status_code=204)
async def delete_requirement(
    requirement_id: UUID,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    req = await db.get(ProjectRequirement, requirement_id)
    if req is None:
        raise HTTPException(status_code=404, detail="Requirement not found")
    await _load_project_for_user(db, req.project_id, user)
    await db.delete(req)
    await db.commit()


@router.post("/projects/{project_id}/verify", response_model=AssuranceProjectDetailOut)
async def verify_assurance_project(
    project_id: UUID,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> AssuranceProjectDetailOut:
    """Run static-evidence verification across every requirement in the project.
    If the monthly budget runs out mid-run, finished results are kept and the
    rest keep their previous result (A18)."""
    project = await _load_project_for_user(db, project_id, user)
    workspace = await db.get(Workspace, project.workspace_id)
    limits, meter = await open_audit_budget(db, workspace, clock=_audit_clock)
    req_rows = list(
        (
            await db.execute(
                select(ProjectRequirement)
                .where(ProjectRequirement.project_id == project.id, ProjectRequirement.retired_at.is_(None))
                .order_by(ProjectRequirement.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    if not req_rows:
        draft = (await db.execute(select(RequirementBaseline.version).where(
            RequirementBaseline.project_id == project.id, RequirementBaseline.status == "draft")
            .order_by(RequirementBaseline.version.desc()).limit(1))).scalar()
        if draft is not None:
            raise HTTPException(status_code=409, detail=f"Confirm requirements baseline version {draft} before verifying.")

    commits = list(
        (
            await db.execute(
                select(Commit)
                .where(Commit.repo_id == project.repo_id)
                .order_by(Commit.committed_at.desc())
                .limit(limits.max_commits_per_audit)
            )
        )
        .scalars()
        .all()
    )
    tickets = list((await db.execute(select(Ticket).where(Ticket.repo_id == project.repo_id))).scalars().all())
    evidence_items = list(
        (
            await db.execute(
                select(EvidenceItem)
                .outerjoin(Commit, EvidenceItem.commit_id == Commit.id)
                .outerjoin(PullRequestSnapshot, EvidenceItem.pull_request_snapshot_id == PullRequestSnapshot.id)
                .where(
                    or_(
                        Commit.repo_id == project.repo_id,
                        PullRequestSnapshot.repo_id == project.repo_id,
                    )
                )
            )
        )
        .scalars()
        .all()
    )

    unanalysed = count_unanalysed(commits)
    open_findings = list((await db.execute(
        select(AssuranceFinding).where(AssuranceFinding.project_id == project.id))).scalars().all())
    skipped: list[str] = []
    previous: dict[UUID, str] = {}
    if req_rows:
        for rid, st in (await db.execute(
                select(RequirementVerification.requirement_id, RequirementVerification.status)
                .where(RequirementVerification.requirement_id.in_([r.id for r in req_rows]))
                .order_by(RequirementVerification.verified_at.asc()))).all():
            previous[rid] = st  # ascending, so the last write is the latest verdict
    verdict_changes: list[dict] = []
    stored: list[RequirementVerification] = []
    from app.verification.engine_select import EngineRunner
    # ADR-0008: one selection path for every caller; v3 is advisory and reads the repository read-only.
    repo_row = await db.get(Repo, project.repo_id)
    runner = EngineRunner.for_repo(getattr(workspace, "github_installation_id", None),
                                   getattr(repo_row, "full_name", None))
    runner.limit_ai(meter.ai, meter.left_usd)
    await runner.attach_runtime_evidence(db, workspace_id=project.workspace_id, repo_id=project.repo_id,
                                         commits=commits)
    for req in req_rows:
        if not meter.can_start_item():
            skipped.append(req.key)
            continue
        engine_out = await runner.verify(req, commits, evidence_items, tickets, open_findings,
                                         unanalysed_commits=unanalysed)
        outcome, engine_ver, verdict_details = engine_out.result, engine_out.engine_version, engine_out.details
        meter.item_done()
        if previous.get(req.id) != outcome.status:
            verdict_changes.append({"key": req.key, "from": previous.get(req.id, "pending"), "to": outcome.status,
                                    "score": outcome.score})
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
            engine_version=engine_ver,
            verdict_details_json=verdict_details,
        )
        db.add(primary_row)
        stored.append(primary_row)

    await db.flush()
    db.add(_run_record(project, "requirement_verify", meter, planned=len(req_rows), commits_scanned=len(commits),
                       skipped=skipped))
    _, coverage = await _build_project_requirements(db, project.id)
    await _record_project_snapshot(db, project, trigger="requirement_verify")
    await record_audit(
        db,
        actor=user.email or user.github_login or str(user.id),
        action="assurance.project_verified",
        entity_type="assurance_project",
        entity_id=str(project.id),
        workspace_id=project.workspace_id,
        repo_id=project.repo_id,
        after={
            "total": coverage.total,
            "verified": coverage.verified,
            "partial": coverage.partial,
            "missing": coverage.missing,
            "coverage_pct": coverage.coverage_pct,
            "stopped_for_budget": bool(skipped),
            "not_checked_this_run": skipped,
            # R12: which verdicts this run changed (unchanged ones are omitted).
            "verdict_changes": verdict_changes,
        },
    )
    shadow_events = await queue_shadow(db, project.workspace_id, stored, commits)
    await db.commit()
    await flush_outbox_events(db, shadow_events)
    await db.refresh(project)

    return await _build_project_detail(db, project)


@router.post("/projects/{project_id}/audit", response_model=AssuranceProjectDetailOut)
async def audit_assurance_project(
    project_id: UUID,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> AssuranceProjectDetailOut:
    """Run deterministic Static Application Audit over commits, diffs, evidence, and PR reviews."""
    started = time.monotonic()
    project = await _load_project_for_user(db, project_id, user)
    workspace = await db.get(Workspace, project.workspace_id)
    limits = await enforce_workspace_audit_budget(db, workspace)

    commits = list(
        (
            await db.execute(
                select(Commit)
                .where(Commit.repo_id == project.repo_id)
                .order_by(Commit.committed_at.desc())
                .limit(limits.max_commits_per_audit)
            )
        )
        .scalars()
        .all()
    )
    evidence_items = list(
        (
            await db.execute(
                select(EvidenceItem)
                .outerjoin(Commit, EvidenceItem.commit_id == Commit.id)
                .outerjoin(PullRequestSnapshot, EvidenceItem.pull_request_snapshot_id == PullRequestSnapshot.id)
                .where(
                    or_(
                        Commit.repo_id == project.repo_id,
                        PullRequestSnapshot.repo_id == project.repo_id,
                    )
                )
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
                    PullRequest.repo_id == project.repo_id,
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

    # Off the event loop: it downloads up to `max_diffs_per_audit` stored diffs.
    detected = await asyncio.to_thread(run_static_repository_audit, commits[: limits.max_diffs_per_audit], evidence_items, merged_prs, reviewed_pr_ids)

    await db.execute(
        delete(AssuranceFinding).where(
            AssuranceFinding.project_id == project.id,
            AssuranceFinding.method == "static_scan",
        )
    )
    await db.flush()

    for finding in detected:
        db.add(
            AssuranceFinding(
                project_id=project.id,
                repo_id=project.repo_id,
                severity=finding.severity,
                category=finding.category,
                title=finding.title,
                description=finding.description,
                file_path=finding.file_path,
                evidence_ref=finding.evidence_ref,
                method=finding.method,
                recommendation=finding.recommendation,
            )
        )

    project.last_audited_at = datetime.now(UTC)
    duration_ms = max(1, int((time.monotonic() - started) * 1000))
    diffs_scanned = sum(1 for c in commits[:50] if c.raw_diff_object_key)
    db.add(
        AssuranceAuditRun(
            project_id=project.id,
            workspace_id=project.workspace_id,
            repo_id=project.repo_id,
            run_type="static_audit",
            duration_ms=duration_ms,
            commits_scanned=len(commits),
            diffs_scanned=diffs_scanned,
            bytes_scanned=0,
            probes_executed=0,
            llm_input_tokens=0,
            llm_output_tokens=0,
            estimated_cost_usd=estimate_audit_cost_usd(duration_ms=duration_ms),
        )
    )
    await db.flush()

    _, finding_counts, readiness = await _build_project_findings(db, project)
    await _sync_finding_history(db, project)
    await _record_project_snapshot(db, project, trigger="static_audit")
    await record_audit(
        db,
        actor=user.email or user.github_login or str(user.id),
        action="assurance.static_audit_completed",
        entity_type="assurance_project",
        entity_id=str(project.id),
        workspace_id=project.workspace_id,
        repo_id=project.repo_id,
        after={
            "readiness_status": readiness,
            "total_findings": finding_counts.total,
            "critical": finding_counts.critical,
            "high": finding_counts.high,
            "medium": finding_counts.medium,
            "low": finding_counts.low,
        },
    )
    await db.commit()
    await db.refresh(project)

    return await _build_project_detail(db, project)


@router.post("/projects/{project_id}/runtime-audit", response_model=AssuranceProjectDetailOut)
async def runtime_audit_assurance_project(
    project_id: UUID,
    payload: RuntimeAuditRequest,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> AssuranceProjectDetailOut:
    """Run opt-in, sandboxed read-only HTTP runtime probes against a confirmed staging URL.
    Each probe is metered; if the budget runs out, routes already probed are
    updated and earlier findings for unprobed routes are kept (A18)."""
    project = await _load_project_for_user(db, project_id, user)
    workspace = await db.get(Workspace, project.workspace_id)
    _, meter = await open_audit_budget(db, workspace, clock=_audit_clock)
    if not payload.confirm_non_production:
        raise HTTPException(
            status_code=400,
            detail="Runtime staging audits are opt-in and require confirm_non_production=true.",
        )

    raw_target = (payload.staging_url or project.staging_url or "").strip()
    if not raw_target:
        raise HTTPException(
            status_code=400,
            detail="A staging URL is required to run runtime probes.",
        )

    try:
        result = await run_runtime_staging_audit(raw_target, probe_paths=payload.probe_paths,
                                                 before_probe=meter.can_start_item,
                                                 after_probe=lambda: meter.item_done(probes=1))
    except StagingUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    stale = delete(AssuranceFinding).where(
        AssuranceFinding.project_id == project.id, AssuranceFinding.method == "runtime_probe")
    if result.stopped:
        # Only replace what this run actually re-probed.
        probed = set(result.probed_paths)
        stale = stale.where(or_(AssuranceFinding.file_path.in_(probed),
                                AssuranceFinding.file_path.is_(None) if "/" in probed else sa_false()))
    await db.execute(stale)
    await db.flush()

    for finding in result.findings:
        db.add(
            AssuranceFinding(
                project_id=project.id,
                repo_id=project.repo_id,
                severity=finding.severity,
                category=finding.category,
                title=finding.title,
                description=finding.description,
                file_path=finding.file_path,
                evidence_ref=finding.evidence_ref,
                method=finding.method,
                recommendation=finding.recommendation,
            )
        )

    project.staging_url = result.base_url
    project.last_runtime_audited_at = datetime.now(UTC)
    run = _run_record(project, "runtime_probe", meter, planned=result.probes_planned)
    if result.stopped:
        run.stop_reason = f"{meter.stopped_reason} Probed: {', '.join(result.probed_paths) or 'none'}."
    db.add(run)
    await db.flush()

    _, finding_counts, readiness = await _build_project_findings(db, project)
    await _sync_finding_history(db, project)
    await _record_project_snapshot(db, project, trigger="runtime_probe")
    await record_audit(
        db,
        actor=user.email or user.github_login or str(user.id),
        action="assurance.runtime_audit_completed",
        entity_type="assurance_project",
        entity_id=str(project.id),
        workspace_id=project.workspace_id,
        repo_id=project.repo_id,
        after={
            "staging_url": result.base_url,
            "probes_executed": result.probes_executed,
            "readiness_status": readiness,
            "total_findings": finding_counts.total,
            "critical": finding_counts.critical,
            "high": finding_counts.high,
        },
    )
    await db.commit()
    await db.refresh(project)

    return await _build_project_detail(db, project)


@router.get("/projects/{project_id}/runs", response_model=list[AssuranceAuditRunOut])
async def list_assurance_audit_runs(
    project_id: UUID,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> list[AssuranceAuditRunOut]:
    """List recent verification/audit runs with measured compute duration and estimated USD cost."""
    project = await _load_project_for_user(db, project_id, user)
    rows = list(
        (
            await db.execute(
                select(AssuranceAuditRun)
                .where(AssuranceAuditRun.project_id == project.id)
                .order_by(AssuranceAuditRun.created_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    return [AssuranceAuditRunOut.model_validate(r) for r in rows]


@router.get("/projects/{project_id}/regressions", response_model=AssuranceRegressionDiffOut | None)
async def get_assurance_project_regressions(
    project_id: UUID,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> AssuranceRegressionDiffOut | None:
    """Compare the latest two AssuranceSnapshots to detect readiness or coverage regressions."""
    project = await _load_project_for_user(db, project_id, user)
    return await _build_latest_regression(db, project.id)


async def create_report_version(db: AsyncSession, project: AssuranceProject, user: User) -> ReportDocument:
    """Freeze the project's current state as the next report version (VS-08).

    The project row is locked so concurrent requests get consecutive version
    numbers; the (project_id, version) unique constraint backs that up."""
    await db.execute(select(AssuranceProject.id).where(AssuranceProject.id == project.id).with_for_update())
    detail = await _build_project_detail(db, project)
    snapshot = await build_report_snapshot(db, project, detail)
    last = (await db.execute(
        select(func.max(ReportDocument.version)).where(ReportDocument.project_id == project.id)
    )).scalar()
    version = (last or 0) + 1
    now = datetime.now(UTC)
    title = f"{project.name}: Delivery Assurance Report"
    digest = input_hash(snapshot)
    meta = {"title": title, "version": version, "generated_at": now.isoformat(), "input_hash": digest,
            "schema_version": SCHEMA_VERSION}
    report = ReportDocument(
        repo_id=project.repo_id, project_id=project.id, report_type=ReportType.ASSURANCE, title=title,
        period_start=project.created_at, period_end=now, status="ready", version=version,
        snapshot_json=snapshot, input_hash=digest, created_by_user_id=user.id,
        summary_text=render_markdown(snapshot, meta),
    )
    db.add(report)
    await db.flush()
    await record_audit(
        db, actor=user.email or user.github_login or str(user.id), action="assurance.report_version_created",
        entity_type="report_document", entity_id=str(report.id), workspace_id=project.workspace_id,
        repo_id=project.repo_id,
        after={"project": project.name, "version": version, "input_hash": digest,
               "readiness_status": snapshot["executive_summary"]["readiness_status"]},
    )
    return report


@router.post("/projects/{project_id}/reports", response_model=ReportVersionOut, status_code=201)
async def create_assurance_report_version(
    project_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> ReportVersionOut:
    """Create the next immutable report version. Viewers can't (non-GET)."""
    project = await _load_project_for_user(db, project_id, user)
    report = await create_report_version(db, project, user)
    await db.commit()
    await db.refresh(report)
    return ReportVersionOut.from_report(report)


@router.get("/projects/{project_id}/reports", response_model=list[ReportVersionOut])
async def list_assurance_report_versions(
    project_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> list[ReportVersionOut]:
    project = await _load_project_for_user(db, project_id, user)
    rows = (await db.execute(
        select(ReportDocument).where(ReportDocument.project_id == project.id, ReportDocument.report_type == ReportType.ASSURANCE)
        .order_by(ReportDocument.version.desc())
    )).scalars().all()
    return [ReportVersionOut.from_report(r) for r in rows]


@router.post("/projects/{project_id}/report", response_model=AssuranceReportOut, status_code=201)
async def publish_assurance_client_report(
    project_id: UUID,
    payload: AssuranceReportRequest | None = None,
    user: User = Depends(require_role(*rbac_matrix.write_roles("milestone_decisions"))),
    db: AsyncSession = Depends(get_db),
) -> AssuranceReportOut:
    """Create a report version and share it in one step (the Requirements &
    Audits page's "Publish" button). The share is a summary-scope, expiring
    link: it leaves out file paths and evidence references, and it always
    expires (30 days when no expiry is given). Sharing outside the workspace
    is a reviewer or admin decision, so other roles can't publish."""
    project = await _load_project_for_user(db, project_id, user)
    report = await create_report_version(db, project, user)
    days = payload.expires_in_days if payload is not None and payload.expires_in_days is not None else 30
    link = await create_share(db, report, user, scope="summary", expires_in_days=days)
    await db.commit()
    await db.refresh(report)
    snapshot = report.snapshot_json or {}
    return AssuranceReportOut(
        report_id=report.id,
        share_token=link.token,
        portal_path=f"/portal/{link.token}",
        title=report.title,
        summary_markdown=render_markdown(redact(snapshot, "summary"), report_meta(report)),
        readiness_status=snapshot["executive_summary"]["readiness_status"],
        coverage_pct=snapshot["executive_summary"]["coverage_pct"],
        expires_at=link.expires_at,
        created_at=report.created_at,
    )


@router.post("/projects/{project_id}/import-tickets", response_model=ImportTicketsResponse)
async def import_project_tickets(
    project_id: UUID,
    payload: ImportTicketsRequest | None = None,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> ImportTicketsResponse:
    """Import synced Jira/Linear tickets as a draft requirements version.
    Nothing becomes a live requirement until a reviewer confirms the draft (A01)."""
    project = await _load_project_for_user(db, project_id, user)
    workspace = await db.get(Workspace, project.workspace_id)
    limits = get_plan_audit_limits(workspace.plan_tier if workspace else None)

    req_body = payload or ImportTicketsRequest()
    stmt = select(Ticket).where(Ticket.repo_id == project.repo_id).order_by(Ticket.key.asc())
    if req_body.statuses:
        stmt = stmt.where(Ticket.status.in_(req_body.statuses))
    if req_body.ticket_keys:
        stmt = stmt.where(Ticket.key.in_(req_body.ticket_keys))
    tickets = list((await db.execute(stmt)).scalars().all())

    draft, imported, skipped = await baselines.create_draft_from_tickets(
        db, project, user, tickets, max_requirements=limits.max_requirements_per_project)
    if draft is not None:
        await _audit_baseline(db, user, project, "assurance.baseline_created", draft,
                              {"source": "tickets", "ticket_keys": imported})
    await record_audit(
        db,
        actor=user.email or user.github_login or str(user.id),
        action="assurance.tickets_imported",
        entity_type="assurance_project",
        entity_id=str(project.id),
        workspace_id=project.workspace_id,
        repo_id=project.repo_id,
        after={"imported_count": len(imported), "skipped_count": len(skipped),
               "baseline_id": str(draft.id) if draft else None},
    )
    await db.commit()
    await db.refresh(project)

    detail = await _build_project_detail(db, project)
    return ImportTicketsResponse(
        imported_count=len(imported),
        skipped_count=len(skipped),
        baseline_id=draft.id if draft else None,
        project=detail,
    )


@router.post("/projects/{project_id}/milestone-decision", response_model=AssuranceProjectDetailOut)
async def record_milestone_decision(
    project_id: UUID,
    payload: MilestoneDecisionRequest,
    # Finding S4: accepting or rejecting a delivery is a reviewer decision,
    # not something any member (including the engineer who built it) can do.
    user: User = Depends(require_role(*rbac_matrix.write_roles("milestone_decisions"))),
    db: AsyncSession = Depends(get_db),
) -> AssuranceProjectDetailOut:
    """
    Record an explicit human decision on a contractor/agency milestone delivery.
    VeriSprint never auto-authorizes payment or concludes contractor dishonesty;
    this endpoint captures the reviewer's sign-off alongside immutable audit history.
    """
    project = await _load_project_for_user(db, project_id, user)
    reviewer = user.email or user.github_login or str(user.id)
    _, finding_counts, readiness = await _build_project_findings(db, project)
    notes = payload.notes.strip()
    overridden = False
    if payload.decision == "approved" and readiness == "not_ready":
        # A16: critical failures block readiness whatever the coverage. A person
        # may still accept the risk, but only on purpose and with a reason.
        if not payload.override_blockers or len(notes) < MIN_OVERRIDE_REASON:
            raise HTTPException(status_code=409, detail=(
                f"Readiness is Not Ready ({finding_counts.critical} critical, {finding_counts.high} high findings open). "
                f"To approve anyway, confirm the override and give a reason of at least {MIN_OVERRIDE_REASON} characters."))
        overridden = True
    project.approval_status = payload.decision
    project.approval_notes = payload.notes.strip() or None
    project.approved_by_email = reviewer
    project.approved_at = datetime.now(UTC)

    await record_audit(
        db,
        actor=reviewer,
        action="assurance.milestone_decision_recorded",
        entity_type="assurance_project",
        entity_id=str(project.id),
        workspace_id=project.workspace_id,
        repo_id=project.repo_id,
        after={
            "decision": payload.decision,
            "contractor_name": project.contractor_name,
            "milestone_name": project.milestone_name,
            "milestone_amount_usd": project.milestone_amount_usd,
            "notes": project.approval_notes,
            "readiness_at_decision": readiness,
            "open_critical": finding_counts.critical,
            "open_high": finding_counts.high,
            "overrode_blockers": overridden,
        },
    )
    await db.commit()
    await db.refresh(project)
    return await _build_project_detail(db, project)


async def _agent_workspace(db: AsyncSession, raw_token: str | None) -> Workspace:
    clean_token = (raw_token or "").strip()
    if not clean_token:
        raise HTTPException(status_code=401, detail="Missing X-VeriSprint-Token header.")
    workspace = (
        await db.execute(select(Workspace).where(Workspace.mcp_token_hash == hash_api_token(clean_token)))
    ).scalar_one_or_none()
    if workspace is None or workspace.status != WorkspaceStatus.ACTIVE:
        raise HTTPException(status_code=401, detail="Invalid, revoked, or inactive workspace token.")
    # Same paywall as every session-authenticated /assurance route (finding S2):
    # a token must not keep the product running after the trial ends.
    if not workspace_has_active_access(workspace):
        raise HTTPException(
            status_code=402,
            detail="This workspace's trial has ended. Subscribe from Settings -> Plan & Billing to keep using agent checks.",
        )
    return workspace


def _pr_run_out(run: PrCheckRun, repo_full_name: str) -> PrCheckRunOut:
    return PrCheckRunOut(
        id=run.id, repo_full_name=repo_full_name, pr_number=run.pr_number, head_sha=run.head_sha, passed=run.passed,
        requires_human_approval=run.requires_human_approval, summary=run.summary, status=run.status,  # type: ignore[arg-type]
        superseded_by_sha=run.superseded_by_sha, stale_reason=run.stale_reason, publish_status=run.publish_status,
        publish_detail=run.publish_detail, created_at=run.created_at)


def _stored_check(run: PrCheckRun, *, reused: bool) -> AgentCheckOut:
    out = AgentCheckOut.model_validate(run.result_json)
    return out.model_copy(update={"check_id": run.id, "pr_number": run.pr_number, "head_sha": run.head_sha,
                                  "status": run.status, "reused": reused, "publish_status": run.publish_status,
                                  "publish_detail": run.publish_detail})


@agent_router.get("/checks", response_model=list[PrCheckRunOut])
async def list_agent_pr_checks(
    repo_full_name: str,
    pr_number: int,
    x_verisprint_token: str | None = Header(default=None, alias="X-VeriSprint-Token"),
    db: AsyncSession = Depends(get_db),
) -> list[PrCheckRunOut]:
    """Every check for one PR, newest first, each marked current or stale."""
    workspace = await _agent_workspace(db, x_verisprint_token)
    repo = (await db.execute(select(Repo).where(Repo.workspace_id == workspace.id,
                                                Repo.full_name == repo_full_name))).scalar_one_or_none()
    if repo is None:
        raise HTTPException(status_code=404, detail=f"Repository {repo_full_name!r} not found in workspace.")
    runs = (await db.execute(select(PrCheckRun).where(PrCheckRun.repo_id == repo.id, PrCheckRun.pr_number == pr_number)
                             .order_by(PrCheckRun.created_at.desc()).limit(50))).scalars().all()
    return [_pr_run_out(r, repo.full_name) for r in runs]


@router.get("/repos/{repo_id}/pr-checks", response_model=list[PrCheckRunOut])
async def list_repo_pr_checks(repo_id: UUID, user: User = Depends(get_internal_user),
                              db: AsyncSession = Depends(get_db)) -> list[PrCheckRunOut]:
    """Recent PR checks for a repository, for the workspace UI."""
    repo = await get_repo_for_user(repo_id, user, db)
    runs = (await db.execute(select(PrCheckRun).where(PrCheckRun.repo_id == repo.id, PrCheckRun.pr_number.is_not(None))
                             .order_by(PrCheckRun.created_at.desc()).limit(25))).scalars().all()
    return [_pr_run_out(r, repo.full_name) for r in runs]


@agent_router.post("/check", response_model=AgentCheckOut)
async def agent_assurance_check(
    payload: AgentCheckRequest,
    x_verisprint_token: str | None = Header(default=None, alias="X-VeriSprint-Token"),
    db: AsyncSession = Depends(get_db),
) -> AgentCheckOut:
    """
    Token-authenticated PR / CI / AI-agent verification check.
    Verifies claims against indexed repository evidence and scans any submitted
    unified PR diff for secrets, stubs, or placeholder code.
    """
    workspace = await _agent_workspace(db, x_verisprint_token)
    await enforce_rate_limit(
        key=f"rl:agent_check:{workspace.id}", max_attempts=AGENT_CHECK_RATE_LIMIT, window_seconds=60
    )

    repo = (
        await db.execute(
            select(Repo).where(Repo.workspace_id == workspace.id, Repo.full_name == payload.repo_full_name)
        )
    ).scalar_one_or_none()
    if repo is None:
        raise HTTPException(status_code=404, detail=f"Repository {payload.repo_full_name!r} not found in workspace.")

    head_sha = payload.commit_sha.strip().lower()
    ledger_key = check_hash = None
    if payload.pr_number is not None:
        if not re.fullmatch(r"[0-9a-f]{7,64}", head_sha):
            raise HTTPException(status_code=422, detail="For a PR check, commit_sha must be the PR head commit SHA.")
        check_hash = input_hash({"claims": [c.strip() for c in payload.claims], "diff": payload.diff_text or "",
                                 "head": head_sha})
        ledger_key = f"pr_check:{repo.id}:{payload.pr_number}:{head_sha}:{check_hash}"
        # A11: the same check on the same head is one logical run and one charge.
        if not await claim_run(db, workspace_id=workspace.id, key=ledger_key, kind="pr_check", revision=head_sha):
            existing = await find_run(db, repo.id, payload.pr_number, head_sha, check_hash)
            if existing is not None:
                return _stored_check(existing, reused=True)
            raise HTTPException(status_code=409, detail="This check is already running; try again shortly.")

    claim_results: list[AgentClaimCheckResult] = []
    if payload.claims:
        # Bounded reads: the most recent history only, never the whole repo per call.
        commits = list((await db.execute(
            select(Commit).where(Commit.repo_id == repo.id)
            .order_by(Commit.committed_at.desc()).limit(AGENT_CHECK_MAX_COMMITS)
        )).scalars().all())
        tickets = list((await db.execute(
            select(Ticket).where(Ticket.repo_id == repo.id)
            .order_by(Ticket.created_at.desc()).limit(AGENT_CHECK_MAX_TICKETS)
        )).scalars().all())
        evidence_items = list(
            (
                await db.execute(
                    select(EvidenceItem)
                    .outerjoin(Commit, EvidenceItem.commit_id == Commit.id)
                    .outerjoin(PullRequestSnapshot, EvidenceItem.pull_request_snapshot_id == PullRequestSnapshot.id)
                    .where(or_(Commit.repo_id == repo.id, PullRequestSnapshot.repo_id == repo.id))
                    .order_by(EvidenceItem.created_at.desc())
                    .limit(AGENT_CHECK_MAX_EVIDENCE)
                )
            )
            .scalars()
            .all()
        )
        from app.verification.engine_select import EngineRunner
        # Same engine selection as every other caller. Never shadowed: these claims are not stored as requirements.
        claim_runner = EngineRunner.for_repo(getattr(workspace, "github_installation_id", None), repo.full_name)
        if claim_runner.may_use_ai:
            left = await remaining_budget_usd(db, workspace)
            claim_runner.limit_ai(claim_runner.spend, lambda: left - claim_runner.spend.usd)
        await claim_runner.attach_runtime_evidence(db, workspace_id=workspace.id, repo_id=repo.id, commits=commits)
        for raw_claim in payload.claims:
            text = raw_claim.strip()
            if not text:
                continue
            temp_req = ProjectRequirement(
                project_id=repo.id,
                key="AGENT",
                title=text[:255],
                description=text,
                category="general",
                priority="must",
            )
            outcome = (await claim_runner.verify(temp_req, commits, evidence_items, tickets,
                                                 unanalysed_commits=count_unanalysed(commits))).result
            claim_results.append(
                AgentClaimCheckResult(
                    claim=text,
                    status=outcome.status,  # type: ignore[arg-type]
                    confidence_band=outcome.confidence_band,  # type: ignore[arg-type]
                    score=outcome.score,
                    method=outcome.method,
                    matched_files=outcome.matched_files,
                    gaps=outcome.gaps,
                )
            )

        if claim_runner.spend.usd:
            # No audit run exists for a check, so the AI spend goes on the ledger, where the monthly cap counts it.
            if ledger_key is not None:
                await db.execute(update(UsageLedgerEntry).where(UsageLedgerEntry.idempotency_key == ledger_key[:200])
                                 .values(cost_usd=round(claim_runner.spend.usd, 6)))
            else:
                await claim_run(db, workspace_id=workspace.id, key=f"agent_check:{uuid4()}", kind="agent_check",
                                revision=head_sha[:64] or None, cost_usd=round(claim_runner.spend.usd, 6))
                await db.commit()

    diff_findings_raw = scan_unified_diff(payload.diff_text, payload.commit_sha) if payload.diff_text else []
    diff_findings: list[dict[str, str | None]] = [
        {
            "severity": f.severity,
            "category": f.category,
            "title": f.title,
            "description": f.description,
            "file_path": f.file_path,
            "method": f.method,
            "recommendation": f.recommendation,
        }
        for f in diff_findings_raw
    ]

    unverified_claims = [c for c in claim_results if c.status != "verified"]
    blocking_diff = [f for f in diff_findings_raw if f.severity in {"critical", "high"}]
    passed = not unverified_claims and not blocking_diff
    requires_human_approval = not passed or any(c.score < 80 for c in claim_results)
    summary = (
        "All submitted claims and static PR diff checks passed (runtime execution not tested)."
        if passed
        else f"Blocked: {len(unverified_claims)} unverified claim(s) and {len(blocking_diff)} critical/high diff finding(s)."
    )
    result = AgentCheckOut(
        passed=passed,
        requires_human_approval=requires_human_approval,
        summary=summary,
        claim_results=claim_results,
        diff_findings=diff_findings,
    )
    if payload.pr_number is None or check_hash is None:
        return result
    superseded = await mark_superseded(db, repo.id, payload.pr_number, head_sha,
                                       f"Checked again at head {head_sha[:12]}")
    pub_status, pub_detail = publish_state()
    run = PrCheckRun(workspace_id=workspace.id, repo_id=repo.id, pr_number=payload.pr_number, head_sha=head_sha,
                     input_hash=check_hash, passed=passed, requires_human_approval=requires_human_approval,
                     summary=summary, result_json=result.model_dump(mode="json"), status="current",
                     publish_status=pub_status, publish_detail=pub_detail)
    db.add(run)
    await db.flush()
    await record_audit(db, actor="agent:token", action="assurance.pr_check_recorded", entity_type="pr_check_run",
                       entity_id=str(run.id), workspace_id=workspace.id, repo_id=repo.id,
                       after={"pr_number": payload.pr_number, "head_sha": head_sha, "passed": passed,
                              "superseded_runs": superseded})
    await db.commit()
    return _stored_check(run, reused=False).model_copy(update={"superseded_runs": superseded})
