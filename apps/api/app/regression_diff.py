"""
Phase 6 Continuous Assurance Regression Diff Engine:
Compares consecutive AssuranceSnapshots ("was ready yesterday, isn't today") to
detect readiness downgrades, requirement status regressions, coverage drops, and
newly introduced static or runtime findings.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.verification.contract import coverage as contract_coverage

_READINESS_RANK: dict[str, int] = {
    "not_ready": 0,
    "needs_review": 1,
    "not_audited": 1,
    "ready_static_only": 2,
    "ready_verified": 3,
}

_REQ_STATUS_RANK: dict[str, int] = {
    "missing": 0,
    "contradicted": 0,
    "inconclusive": 0,
    "unverifiable": 0,
    "pending": 0,
    "not_assessed": 0,
    "partial": 1,
    "verified": 2,
}


@dataclass
class RequirementDelta:
    key: str
    previous_status: str
    current_status: str


@dataclass
class RegressionDiffReport:
    has_previous_snapshot: bool
    has_regression: bool
    readiness_regressed: bool
    previous_readiness: str | None
    current_readiness: str
    coverage_delta_pct: float
    regressed_requirements: list[RequirementDelta] = field(default_factory=list)
    improved_requirements: list[RequirementDelta] = field(default_factory=list)
    new_findings: list[str] = field(default_factory=list)
    resolved_findings: list[str] = field(default_factory=list)
    summary: str = ""


def finding_fingerprint(severity: str, category: str, file_path: str | None, title: str) -> str:
    return f"{severity}:{category}:{file_path or '*'}:{title}"


def compute_regression_diff(previous: Any | None, current: Any) -> RegressionDiffReport:
    """Compare a current AssuranceSnapshot against the immediately preceding snapshot."""
    if previous is None:
        return RegressionDiffReport(
            has_previous_snapshot=False,
            has_regression=False,
            readiness_regressed=False,
            previous_readiness=None,
            current_readiness=str(current.readiness_status),
            coverage_delta_pct=0.0,
            summary="Baseline assurance snapshot recorded. Future runs will diff against this baseline.",
        )

    prev_readiness = str(previous.readiness_status)
    curr_readiness = str(current.readiness_status)
    readiness_regressed = _READINESS_RANK.get(curr_readiness, 1) < _READINESS_RANK.get(prev_readiness, 1)

    prev_reqs: dict[str, str] = dict(previous.requirement_statuses_json or {})
    curr_reqs: dict[str, str] = dict(current.requirement_statuses_json or {})
    # Recomputed from the stored statuses under the current contract, so a snapshot written under an older coverage
    # definition (verified + half of partial) never shows as a coverage drop.
    if prev_reqs and curr_reqs:
        coverage_delta = round(contract_coverage(curr_reqs.values()).coverage_pct
                               - contract_coverage(prev_reqs.values()).coverage_pct, 1)
    else:
        coverage_delta = round(float(current.coverage_pct) - float(previous.coverage_pct), 1)
    regressed_reqs: list[RequirementDelta] = []
    improved_reqs: list[RequirementDelta] = []
    for key in sorted(set(prev_reqs) & set(curr_reqs)):
        p_st = str(prev_reqs[key])
        c_st = str(curr_reqs[key])
        p_rank = _REQ_STATUS_RANK.get(p_st, 0)
        c_rank = _REQ_STATUS_RANK.get(c_st, 0)
        if c_rank < p_rank:
            regressed_reqs.append(RequirementDelta(key=key, previous_status=p_st, current_status=c_st))
        elif c_rank > p_rank:
            improved_reqs.append(RequirementDelta(key=key, previous_status=p_st, current_status=c_st))

    prev_findings = set(previous.finding_keys_json or [])
    curr_findings = set(current.finding_keys_json or [])
    new_findings = sorted(curr_findings - prev_findings)
    resolved_findings = sorted(prev_findings - curr_findings)

    has_regression = bool(readiness_regressed or regressed_reqs or new_findings)

    if has_regression:
        parts: list[str] = []
        if readiness_regressed:
            parts.append(f"readiness dropped from {prev_readiness} to {curr_readiness}")
        if regressed_reqs:
            keys = ", ".join(r.key for r in regressed_reqs[:5])
            parts.append(f"{len(regressed_reqs)} requirement(s) regressed ({keys})")
        if new_findings:
            parts.append(f"{len(new_findings)} new audit finding(s) introduced")
        summary = "Regression detected: " + "; ".join(parts) + "."
    elif improved_reqs or resolved_findings or coverage_delta > 0:
        summary = (
            f"Improved since previous snapshot: {len(improved_reqs)} requirement(s) improved, "
            f"{len(resolved_findings)} finding(s) resolved (coverage {coverage_delta:+.1f}%)."
        )
    else:
        summary = "No regressions detected since the previous assurance snapshot."

    return RegressionDiffReport(
        has_previous_snapshot=True,
        has_regression=has_regression,
        readiness_regressed=readiness_regressed,
        previous_readiness=prev_readiness,
        current_readiness=curr_readiness,
        coverage_delta_pct=coverage_delta,
        regressed_requirements=regressed_reqs,
        improved_requirements=improved_reqs,
        new_findings=new_findings,
        resolved_findings=resolved_findings,
        summary=summary,
    )
