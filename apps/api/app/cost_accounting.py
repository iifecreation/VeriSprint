"""
Phase 4 & 6 Per-Audit Cost Accounting and Plan Cost Caps:
Tracks compute duration, scanned repository volume, runtime probes, and LLM
token usage for every assurance run, and enforces per-plan monthly audit caps
and repository scan size limits to prevent negative-margin runs.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AssuranceAuditRun, UsageLedgerEntry, Workspace, WorkspacePlanTier
from app.llm_usage import AISpend

# Conservative unit cost rates (USD) for internal COGS accounting:
COMPUTE_USD_PER_MS = 0.000002          # $0.002 / second of worker compute
STORAGE_SCAN_USD_PER_MB = 0.00005      # $0.05 / GB of diff/object scan
RUNTIME_PROBE_USD_PER_CALL = 0.0001    # $0.0001 / sandboxed HTTP probe
LLM_INPUT_USD_PER_TOKEN = 3.0 / 1_000_000
LLM_OUTPUT_USD_PER_TOKEN = 15.0 / 1_000_000


@dataclass(frozen=True)
class PlanAuditLimits:
    plan_tier: str
    max_commits_per_audit: int
    max_diffs_per_audit: int
    max_requirements_per_project: int
    max_monthly_audit_runs: int
    monthly_cost_cap_usd: float


_PLAN_LIMITS: dict[WorkspacePlanTier, PlanAuditLimits] = {
    WorkspacePlanTier.FREE: PlanAuditLimits(
        plan_tier="free",
        max_commits_per_audit=50,
        max_diffs_per_audit=20,
        max_requirements_per_project=25,
        max_monthly_audit_runs=30,
        monthly_cost_cap_usd=2.0,
    ),
    WorkspacePlanTier.TEAM: PlanAuditLimits(
        plan_tier="team",
        max_commits_per_audit=150,
        max_diffs_per_audit=40,
        max_requirements_per_project=100,
        max_monthly_audit_runs=150,
        monthly_cost_cap_usd=15.0,
    ),
    WorkspacePlanTier.GROWTH: PlanAuditLimits(
        plan_tier="growth",
        max_commits_per_audit=300,
        max_diffs_per_audit=80,
        max_requirements_per_project=200,
        max_monthly_audit_runs=400,
        monthly_cost_cap_usd=40.0,
    ),
    WorkspacePlanTier.AGENCY: PlanAuditLimits(
        plan_tier="agency",
        max_commits_per_audit=500,
        max_diffs_per_audit=120,
        max_requirements_per_project=300,
        max_monthly_audit_runs=800,
        monthly_cost_cap_usd=80.0,
    ),
    WorkspacePlanTier.ENTERPRISE: PlanAuditLimits(
        plan_tier="enterprise",
        max_commits_per_audit=1000,
        max_diffs_per_audit=200,
        max_requirements_per_project=500,
        max_monthly_audit_runs=2500,
        monthly_cost_cap_usd=250.0,
    ),
}


def get_plan_audit_limits(plan_tier: WorkspacePlanTier | None) -> PlanAuditLimits:
    return _PLAN_LIMITS.get(plan_tier or WorkspacePlanTier.FREE, _PLAN_LIMITS[WorkspacePlanTier.FREE])


def estimate_audit_cost_usd(
    *,
    duration_ms: int,
    bytes_scanned: int = 0,
    probes_executed: int = 0,
    llm_input_tokens: int = 0,
    llm_output_tokens: int = 0,
    llm_cost_usd: float = 0.0,
) -> float:
    """Compute a deterministic USD cost estimate for one verification or audit run.

    Pass `llm_cost_usd` when the calls were priced by the model that answered (app/llm_usage.py); the token arguments
    price at a flat rate and are for callers that only know token counts. Never pass both."""
    compute_cost = max(0, duration_ms) * COMPUTE_USD_PER_MS
    scan_cost = (max(0, bytes_scanned) / (1024 * 1024)) * STORAGE_SCAN_USD_PER_MB
    probe_cost = max(0, probes_executed) * RUNTIME_PROBE_USD_PER_CALL
    token_cost = (
        max(0, llm_input_tokens) * LLM_INPUT_USD_PER_TOKEN
        + max(0, llm_output_tokens) * LLM_OUTPUT_USD_PER_TOKEN
    )
    return round(compute_cost + scan_cost + probe_cost + token_cost + max(0.0, llm_cost_usd), 6)


async def get_monthly_workspace_usage(db: AsyncSession, workspace_id: object) -> tuple[int, float]:
    """Return (runs_this_month, estimated_cost_usd_this_month) for a workspace."""
    month_start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    row = (
        await db.execute(
            select(
                func.count(AssuranceAuditRun.id),
                func.coalesce(func.sum(AssuranceAuditRun.estimated_cost_usd), 0.0),
            ).where(
                AssuranceAuditRun.workspace_id == workspace_id,
                AssuranceAuditRun.created_at >= month_start,
            )
        )
    ).one()
    # Agent and PR checks have no audit run; their AI spend is in the usage ledger. `push_reverify` entries are left out
    # because the same run's cost is already in its audit run.
    checks = await db.scalar(select(func.coalesce(func.sum(UsageLedgerEntry.cost_usd), 0.0)).where(
        UsageLedgerEntry.workspace_id == workspace_id, UsageLedgerEntry.created_at >= month_start,
        UsageLedgerEntry.kind.in_(("pr_check", "agent_check"))))
    return int(row[0] or 0), round(float(row[1] or 0.0) + float(checks or 0.0), 6)


async def remaining_budget_usd(db: AsyncSession, workspace: Workspace) -> float:
    """What the workspace has left of this month's cost cap (0 when spent)."""
    _, used = await get_monthly_workspace_usage(db, workspace.id)
    return max(0.0, get_plan_audit_limits(workspace.plan_tier).monthly_cost_cap_usd - used)


async def enforce_workspace_audit_budget(db: AsyncSession, workspace: Workspace | None) -> PlanAuditLimits:
    """Verify the workspace has remaining monthly audit runs and cost cap budget."""
    limits = get_plan_audit_limits(workspace.plan_tier if workspace else WorkspacePlanTier.FREE)
    if workspace is None:
        return limits

    runs_used, cost_used = await get_monthly_workspace_usage(db, workspace.id)
    if runs_used >= limits.max_monthly_audit_runs:
        raise HTTPException(
            status_code=429,
            detail=(
                f"Monthly assurance audit limit reached ({runs_used}/{limits.max_monthly_audit_runs} runs on "
                f"{limits.plan_tier} plan). Upgrade from Settings -> Plan & Billing for higher audit volume."
            ),
        )
    if cost_used >= limits.monthly_cost_cap_usd:
        raise HTTPException(
            status_code=429,
            detail=(
                f"Monthly assurance compute cap reached (${cost_used:.2f}/${limits.monthly_cost_cap_usd:.2f} on "
                f"{limits.plan_tier} plan). Upgrade your plan to continue running automated audits."
            ),
        )
    return limits


def _usd(amount: float) -> str:
    """Dollars with enough precision that small run costs don't read as $0."""
    return f"${amount:.2f}" if amount >= 1 else f"${amount:.6f}".rstrip("0").rstrip(".") if amount else "$0"


@dataclass
class BudgetMeter:
    """Tracks what a run has cost so far against the workspace's remaining
    monthly budget, so the run can stop between work items (A18).

    A run may start an item only if the cost so far plus one more item at the
    average cost per item so far still fits. The final cost is reconciled from
    what actually ran, not from the plan."""

    remaining_usd: float
    clock: Callable[[], float] = time.monotonic
    started: float = field(default=0.0)
    probes: int = 0
    bytes_scanned: int = 0
    items_done: int = 0
    stopped_reason: str | None = None
    ai: AISpend = field(default_factory=AISpend)

    def __post_init__(self) -> None:
        if not self.started:
            self.started = self.clock()

    def elapsed_ms(self) -> int:
        return max(1, int((self.clock() - self.started) * 1000))

    def spent_usd(self, elapsed_ms: int | None = None) -> float:
        return estimate_audit_cost_usd(duration_ms=self.elapsed_ms() if elapsed_ms is None else elapsed_ms,
                                       bytes_scanned=self.bytes_scanned, probes_executed=self.probes,
                                       llm_cost_usd=self.ai.usd)

    def left_usd(self) -> float:
        return max(0.0, self.remaining_usd - self.spent_usd())

    def can_start_item(self) -> bool:
        if self.stopped_reason:
            return False
        spent = self.spent_usd()
        next_item = spent / self.items_done if self.items_done else 0.0
        if spent + next_item > self.remaining_usd:
            self.stopped_reason = (
                f"Monthly compute budget reached during the run ({_usd(spent)} used of {_usd(self.remaining_usd)} "
                f"remaining) after {self.items_done} item(s). Finished items were kept; the rest were not checked.")
            return False
        return True

    def item_done(self, *, probes: int = 0, bytes_scanned: int = 0) -> None:
        self.items_done += 1
        self.probes += probes
        self.bytes_scanned += bytes_scanned


async def open_audit_budget(
    db: AsyncSession, workspace: Workspace | None, *, clock: Callable[[], float] = time.monotonic,
) -> tuple[PlanAuditLimits, BudgetMeter]:
    """Check and reserve the workspace's audit budget for one run.

    A transaction-scoped advisory lock serializes audit runs per workspace, so
    two concurrent runs can't both spend the same remaining budget. The lock is
    released when the request's transaction ends."""
    if workspace is not None:
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"audit-budget:{workspace.id}"})
    limits = await enforce_workspace_audit_budget(db, workspace)
    remaining = limits.monthly_cost_cap_usd
    if workspace is not None:
        _, cost_used = await get_monthly_workspace_usage(db, workspace.id)
        remaining = max(0.0, limits.monthly_cost_cap_usd - cost_used)
    return limits, BudgetMeter(remaining_usd=remaining, clock=clock)
