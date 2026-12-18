"""What the engine v3 pilot shows, and whether it has to stop (ADR-0015). Read-only.

v3 is compared with two things that mean different things:
  * the primary engine's verdict: disagreement is something to read, not an error of either engine;
  * a human's decision on the same verdict (confirm or override in the review queue): the only ground truth here. The
    reviewer saw the primary verdict, not v3's, so the label is independent of v3 but anchored to the primary engine.

The outcome is `stop`, `insufficient_data` or `review`. There is no "approved": a pilot on a few agreeing workspaces is
not the blind evaluation the release gate requires, and this report cannot replace it.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AssuranceProject,
    ProjectRequirement,
    RequirementVerification,
    VerdictReview,
    VerificationShadowResult,
)
from app.verification.pilot import ENGINE_ERROR
from app.verification.seal_audit import audit_stored_seals


@dataclass(frozen=True)
class StopRules:
    """Proposed limits; the owner sets them in the pilot plan before the start, not after seeing results."""

    max_false_approvals: int = 0          # v3 says verified, a human says it is not
    max_engine_error_rate: float = 0.02
    max_lost_rate: float = 0.05           # stored verdicts in the pilot that never got a shadow result
    max_p95_latency_ms: int = 120_000
    min_runs_for_rates: int = 50          # below this, one event would decide a rate
    min_human_labels: int = 100           # before the outcome can be `review`


def upper_bound(k: int, n: int, confidence: float = 0.95) -> float:
    """One-sided exact (Clopper-Pearson) upper bound on a rate: what k events in n trials still allow."""
    if n == 0 or k >= n:
        return 1.0

    def cdf(p: float) -> float:
        return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if cdf(mid) > 1 - confidence else (lo, mid)
    return hi


def _percentile(values: list[int], q: float) -> int | None:
    return sorted(values)[min(len(values) - 1, math.ceil(q * len(values)) - 1)] if values else None


async def build_report(db: AsyncSession, workspace_ids: list[UUID], since: datetime, until: datetime,
                       rules: StopRules | None = None) -> dict[str, Any]:
    rules = rules or StopRules()
    shadows = list((await db.execute(select(VerificationShadowResult).where(
        VerificationShadowResult.workspace_id.in_(workspace_ids), VerificationShadowResult.created_at >= since,
        VerificationShadowResult.created_at < until))).scalars())
    # Engine verdicts stored in the window; a human's manual verdict is a label, not something to shadow.
    expected = (await db.execute(
        select(RequirementVerification.id, RequirementVerification.engine_version)
        .join(ProjectRequirement, RequirementVerification.requirement_id == ProjectRequirement.id)
        .join(AssuranceProject, ProjectRequirement.project_id == AssuranceProject.id)
        .where(AssuranceProject.workspace_id.in_(workspace_ids), RequirementVerification.verified_at >= since,
               RequirementVerification.verified_at < until, RequirementVerification.method != "manual"))).all()
    primary_ids = [s.primary_verification_id for s in shadows if s.primary_verification_id]
    human: dict[UUID, str] = {}
    for r in (await db.execute(select(VerdictReview).where(
            VerdictReview.verification_id.in_(primary_ids), VerdictReview.decision.in_(("confirm", "override")))
            .order_by(VerdictReview.created_at.asc()))).scalars():
        human[r.verification_id] = (r.final_status if r.decision == "override" else r.original_status) or ""

    n = len(shadows)
    crashed = sum(1 for s in shadows if (s.details_json or {}).get("abstention_reason") == ENGINE_ERROR)
    have = {p for p in primary_ids}
    lost = sum(1 for vid, _ in expected if vid not in have)
    visible_v3 = sum(1 for _, version in expected if (version or "").startswith("3."))
    labelled = [(s, human[s.primary_verification_id]) for s in shadows
                if s.primary_verification_id in human and human[s.primary_verification_id]]
    said_verified = [(s, h) for s, h in labelled if s.status == "verified"]
    false_approvals = [s for s, h in said_verified if h != "verified"]
    missed = sum(1 for s, h in labelled if h == "verified" and s.status != "verified")
    primary_false = sum(1 for s, h in labelled if s.primary_status == "verified" and h != "verified")
    latencies = [s.latency_ms for s in shadows if s.latency_ms]
    p95 = _percentile(latencies, 0.95)
    seals: Counter = Counter()
    for ws in workspace_ids:
        seals += (await audit_stored_seals(db, ws)).counts

    stop: list[str] = []
    if len(false_approvals) > rules.max_false_approvals:
        stop.append(f"{len(false_approvals)} verdict(s) v3 would have approved and a human rejected")
    if seals["tampered"]:
        stop.append(f"{seals['tampered']} stored verdict(s) fail their integrity seal")
    if visible_v3:
        stop.append(f"{visible_v3} v3 verdict(s) were shown to pilot workspaces as the primary result")
    if sum(s.ai_cost_usd for s in shadows) > 0:
        stop.append("a shadow run was charged for AI; the pilot must not call a model")
    if n >= rules.min_runs_for_rates and crashed / n > rules.max_engine_error_rate:
        stop.append(f"the engine crashed on {crashed} of {n} runs")
    if len(expected) >= rules.min_runs_for_rates and lost / len(expected) > rules.max_lost_rate:
        stop.append(f"{lost} of {len(expected)} verdicts never got a shadow result")
    if n >= rules.min_runs_for_rates and p95 is not None and p95 > rules.max_p95_latency_ms:
        stop.append(f"p95 run time {p95} ms is over {rules.max_p95_latency_ms} ms")
    outcome = "stop" if stop else "review" if len(labelled) >= rules.min_human_labels else "insufficient_data"
    return {
        "outcome": outcome, "stop_reasons": stop,
        "note": "Exploratory. Not the blind evaluation the release gate requires, and no basis for enforcement.",
        "period": {"since": since.isoformat(), "until": until.isoformat()}, "workspaces": len(workspace_ids),
        "rules": rules.__dict__,
        "runs": {"shadow_results": n, "verdicts_in_period": len(expected), "lost": lost, "engine_crashes": crashed,
                 "blocked": sum(1 for s in shadows if s.status == "blocked"),
                 "partial_snapshot": sum(1 for s in shadows if not s.snapshot_complete),
                 "latency_ms": {"p50": _percentile(latencies, 0.5), "p95": p95},
                 "engine_versions": dict(Counter(s.engine_version for s in shadows))},
        "versus_primary": {"same_status": sum(1 for s in shadows if s.status == s.primary_status),
                           "pairs": dict(sorted(Counter(f"{s.primary_status} -> {s.status}" for s in shadows).items()))},
        "versus_human": {
            "labels": len(labelled), "v3_verified": len(said_verified), "v3_false_approvals": len(false_approvals),
            "v3_false_approval_rate_upper_95": round(upper_bound(len(false_approvals), len(said_verified)), 4),
            "v3_withheld_but_human_verified": missed, "primary_false_approvals": primary_false},
        # Ids only: enough to open the case, no requirement text or customer code.
        "to_read": {"v3_false_approvals": [str(s.id) for s in false_approvals][:100],
                    "v3_verified_primary_not_unreviewed": [
                        str(s.id) for s in shadows if s.status == "verified" and s.primary_status != "verified"
                        and s.primary_verification_id not in human][:100]},
        "seals": dict(seals),
    }
