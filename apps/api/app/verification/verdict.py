"""Deterministic final verdict engine (ADR-0007).

Every verdict is produced by fixed, auditable rules recorded in `rule_trace`.
An AI judge can confirm, downgrade, or veto — it can NEVER be the sole
authority for `verified` and can NEVER override deterministic blocking findings.
"""
from __future__ import annotations

from app.verification import ENGINE_VERSION
from app.verification.ai_judge import JudgeOutcome
from app.verification.types import (
    CriterionAssessment,
    Finding,
    ParsedDiff,
    RuntimeObservation,
    VerdictV2,
)

_BLOCKING_KINDS = frozenset({
    "stub",
    "unregistered_entrypoint",
    "generated_only",
    "doc_or_style_only",
    "hardcoded_data",
    "hardcoded_secret",
    "security_vulnerability",
})

_NON_APPROVABLE_MAJOR_KINDS = frozenset({
    "todo",
    "unreachable",
    "guard_order",
    "flag_off",
    "dead_ui_action",
    "tautological_test",
    "mocked_subject",
})


def compute_verdict(
    *,
    parsed: ParsedDiff,
    is_verifiable: bool,
    unverifiable_reason: str | None,
    assessments: list[CriterionAssessment],
    findings: list[Finding],
    runtime: list[RuntimeObservation],
    security_critical: bool,
    critical_reasons: list[str],
    history_nonempty: bool,
    has_claims: bool,
    judge: JudgeOutcome,
) -> VerdictV2:
    trace: list[str] = []
    gaps: list[str] = []
    limitations: list[str] = []
    review_reasons: list[str] = []

    if not runtime:
        limitations.append("Static diff analysis only — runtime browser/API behaviour was not executed.")
    if judge.error:
        limitations.append(f"AI semantic judge unavailable ({judge.error}); verdict is deterministic-only.")

    # Collect gaps from criteria and findings
    for a in assessments:
        gaps.extend(a.gaps)
    for f in findings:
        gaps.append(f"[{f.kind}] {f.path}{f':{f.line}' if f.line else ''}: {f.detail}")

    coverage = {
        "criteria_total": len(assessments),
        "criteria_strong_code": sum(1 for a in assessments if a.grounding == "strong"),
        "criteria_weak_code": sum(1 for a in assessments if a.grounding == "weak"),
        "criteria_meaningful_test": sum(1 for a in assessments if a.test == "meaningful"),
        "criteria_ineffective_test": sum(1 for a in assessments if a.test == "ineffective"),
        "findings_total": len(findings),
        "findings_blocking": sum(1 for f in findings if f.severity == "blocking"),
    }

    judge_usage = {
        "used": judge.used,
        "model": judge.model,
        "input_tokens": judge.input_tokens,
        "output_tokens": judge.output_tokens,
        "cost_usd": judge.cost_usd,
        "latency_ms": judge.latency_ms,
        "error": judge.error,
    }

    def _make(
        status: str,
        band: str,
        *,
        abstention: str | None = None,
        needs_review: bool = False,
    ) -> VerdictV2:
        if security_critical and status in ("verified", "partial") and not any(r.result == "pass" for r in runtime):
            needs_review = True
            review_reasons.append(
                f"Security-critical requirement ({', '.join(critical_reasons)}) has no passing runtime verification."
            )
        if any(f.kind == "injection" for f in findings):
            needs_review = True
            review_reasons.append("Prompt-injection attempt detected in repository/claim text.")
        return VerdictV2(
            status=status,
            confidence_band=band,
            engine_version=ENGINE_VERSION,
            rule_trace=trace,
            criteria=assessments,
            findings=findings,
            gaps=gaps[:25],
            limitations=limitations,
            needs_human_review=needs_review,
            review_reasons=review_reasons,
            abstention_reason=abstention,
            security_critical=security_critical,
            critical_reasons=critical_reasons,
            judge_used=judge.used,
            judge_usage=judge_usage,
            coverage=coverage,
        )

    # Rule 1: Requirement checkability
    if not is_verifiable:
        trace.append("R1:unverifiable_requirement")
        return _make("unverifiable", "high", abstention=unverifiable_reason, needs_review=True)

    # Rule 2: Runtime failure overrides static signals
    runtime_fails = [r for r in runtime if r.result == "fail"]
    if runtime_fails:
        trace.append("R2:runtime_failure")
        for rf in runtime_fails:
            gaps.append(f"Runtime verification failed ({rf.method}): {rf.artifact or 'no artifact'}")
        review_reasons.append("Runtime check failed.")
        return _make("contradicted", "high", needs_review=True)

    # Rule 3: Empty / missing diff handling
    if parsed.empty:
        if parsed.truncated:
            trace.append("R3a:diff_unavailable_or_truncated")
            return _make(
                "inconclusive",
                "low",
                abstention="Source diff is unavailable or truncated; cannot verify implementation.",
                needs_review=True,
            )
        if not history_nonempty:
            trace.append("R3b:empty_history")
            return _make(
                "inconclusive",
                "low",
                abstention="Repository has no indexed history; absence cannot be established.",
                needs_review=True,
            )
        if has_claims:
            # Claims without any code diff at all -> check whether claims are unrelated (missing) vs unbacked
            trace.append("R3c:no_diff_with_history")
            return _make("missing", "high", needs_review=False)
        trace.append("R3d:missing_in_nonempty_history")
        return _make("missing", "high", needs_review=False)

    # Rule 4: Blocking structural contradictions
    blocking = [f for f in findings if f.severity == "blocking" or f.kind in _BLOCKING_KINDS]
    if blocking:
        trace.append("R4:blocking_contradiction:" + ",".join(sorted({f.kind for f in blocking})))
        review_reasons.append(f"Blocking contradiction(s): {', '.join(sorted({f.kind for f in blocking}))}.")
        return _make("contradicted", "high", needs_review=True)

    # Rule 5: External delegation or truncated diff without full strong local proof
    has_ext = any(f.kind == "external_delegation" for f in findings)
    all_strong = all(a.grounding == "strong" for a in assessments if a.criterion.mandatory)
    if has_ext and not all_strong:
        trace.append("R5a:external_delegation_inconclusive")
        return _make(
            "inconclusive",
            "low",
            abstention="Implementation delegates to external/unavailable code that cannot be inspected.",
            needs_review=True,
        )
    if parsed.truncated and not all_strong:
        trace.append("R5b:truncated_diff_inconclusive")
        return _make(
            "inconclusive",
            "low",
            abstention="Diff is truncated and not all mandatory criteria are proven by the visible portion.",
            needs_review=True,
        )

    # Rule 6: Zero grounding in diff
    any_grounding = any(a.grounding in ("strong", "weak") for a in assessments)
    if not any_grounding:
        if any(f.kind == "todo" for f in findings):
            trace.append("R6a:todo_only_contradicted")
            review_reasons.append("Only TODO/placeholder markers matched; no implementation code.")
            return _make("contradicted", "high", needs_review=True)
        if any(f.kind == "flag_off" for f in findings):
            trace.append("R6b:flag_off_contradicted")
            return _make("contradicted", "high", needs_review=True)
        if history_nonempty:
            trace.append("R6c:no_matching_code_missing")
            return _make("missing", "medium", needs_review=False)
        trace.append("R6d:no_matching_code_inconclusive")
        return _make("inconclusive", "low", abstention="No matching code in diff.", needs_review=True)

    # Rule 7: AI judge veto / contradiction (AI can downgrade, never upgrade)
    if judge.used:
        if judge.overall_contradiction or any(a.judge == "contradicted" for a in assessments):
            trace.append("R7a:ai_judge_contradiction_veto")
            review_reasons.append(f"AI semantic judge flagged contradiction: {judge.contradiction_reason or 'see criteria'}")
            return _make("partial" if any_grounding else "contradicted", "medium", needs_review=True)
        if all(a.judge == "insufficient" for a in assessments if a.criterion.mandatory):
            trace.append("R7b:ai_judge_insufficient")
            return _make(
                "inconclusive",
                "low",
                abstention="AI semantic judge found diff insufficient to decide any mandatory criterion.",
                needs_review=True,
            )
        if any(a.judge in ("insufficient", "partially_supported") for a in assessments if a.criterion.mandatory):
            trace.append("R7c:ai_judge_downgrade_partial")
            review_reasons.append("AI semantic judge found one or more criteria only partially supported.")
            return _make("partial", "medium", needs_review=True)

    # Rule 8: Non-approvable defects or incomplete grounding/tests -> partial
    major_defects = [f for f in findings if f.kind in _NON_APPROVABLE_MAJOR_KINDS]
    all_tests_meaningful = all(a.test == "meaningful" for a in assessments if a.criterion.mandatory)

    if major_defects:
        trace.append("R8a:major_defects:" + ",".join(sorted({f.kind for f in major_defects})))
        return _make("partial", "medium", needs_review=security_critical)

    if not all_strong:
        trace.append("R8b:incomplete_code_grounding")
        return _make("partial", "medium", needs_review=security_critical)

    if not all_tests_meaningful:
        trace.append("R8c:missing_or_ineffective_tests")
        return _make("partial", "medium", needs_review=security_critical)

    # Rule 8d: an authorised runtime check that could not run (e.g. missing provider
    # credentials) is disclosed, and for security-critical work it blocks approval.
    runtime_blocked = [r for r in runtime if r.result == "blocked"]
    if runtime_blocked:
        for rb in runtime_blocked:
            gaps.append(f"Runtime verification blocked ({rb.method}): {rb.artifact or 'no reason recorded'}")
        limitations.append("One or more runtime checks were blocked; behaviour at runtime is unverified.")
        if security_critical and not any(r.result == "pass" for r in runtime):
            trace.append("R8d:runtime_blocked_security_critical")
            review_reasons.append("Runtime verification blocked on a security-critical requirement.")
            return _make("partial", "medium", needs_review=True)

    # Rule 9: All mandatory criteria have strong code grounding, meaningful tests,
    # zero blocking/major defects, no runtime failure, and no AI veto.
    trace.append("R9:all_criteria_grounded_and_tested")
    band = "high" if any(r.result == "pass" for r in runtime) else "medium"
    return _make("verified", band, needs_review=False)
