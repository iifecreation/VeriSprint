"""Deterministic verdict rules for engine v3 (ADR-0008).

Two levels, both pure functions with a recorded rule trace:

1. `assess_criterion` decides each obligation: satisfied | contradicted | unproven | not_checkable.
   SATISFIED requires ALL of
     - deterministic implementation evidence "strong", with at least one valid code citation;
     - production reachability proven (reachable or a registered entry point);
     - flag state none/enabled (unresolved and disabled both fail);
     - a meaningful test that exercises a linked symbol and targets this criterion (executed-pass, or
       meaningful but unexecuted), or an authorised passing runtime observation for this criterion;
     - no blocking/major defect in the linked symbols;
     - the AI stage, when it ran, did not say partial/contradicted/insufficient.
   Absence of a complaint is never evidence.
2. `decide` aggregates. The AI can only withhold approval; it cannot create a satisfied criterion.
"""
from __future__ import annotations

from app.verification.v3.model import (
    FLAG_OFF,
    FLAG_UNRESOLVED,
    REACH_ENTRYPOINT,
    REACH_REACHABLE,
    REACH_TEST_ONLY,
    REACH_UNREFERENCED,
    CriterionResult,
    Finding,
)

BLOCKING_IN_LINKED = frozenset({"dead_implementation", "stub", "hardcoded_return", "hardcoded_data", "disabled_code", "flag_off",
                                "missing_module", "undefined_reference", "dangling_api_call"})
MAJOR_IN_LINKED = frozenset({"todo", "unreachable", "security_bypass", "dead_ui_action", "undeclared_dependency"})
# flag_unresolved is not listed: it is carried by CriterionResult.flag_state and treated as missing *context*
# (the production value is unknown), so it yields inconclusive rather than a claim that work is incomplete.
CHANGE_WIDE_BLOCKING = frozenset({"hardcoded_secret", "sql_injection"})


def assess_criterion(cr: CriterionResult, linked_findings: list[Finding]) -> None:
    ob = cr.obligation
    if not ob.checkable:
        cr.status = "not_checkable"
        cr.gaps.append(f"Not objectively checkable: {ob.text}")
        return
    contra: list[str] = []
    for f in linked_findings:
        if f.kind in BLOCKING_IN_LINKED:
            contra.append(f"[{f.kind}] {f.path}:{f.line or '?'} {f.detail}")
    if cr.reachability in (REACH_UNREFERENCED, REACH_TEST_ONLY):
        contra.append(f"Implementing code is not reachable from any production entry point ({cr.reachability}).")
    if cr.flag_state == FLAG_OFF:
        contra.append("Implementing code is disabled by a feature flag in production configuration.")
    if cr.test_evidence == "failing":
        contra.append("An executed test for this criterion fails.")
    if cr.runtime_evidence == "fail":
        contra.append("An authorised runtime check for this criterion failed.")
    if contra:
        cr.status = "contradicted"
        cr.contradictions.extend(contra)
        return

    missing: list[str] = []
    context: list[str] = []
    if cr.implementation != "strong":
        missing.append("implementation evidence is " + ("partial" if cr.implementation == "partial" else "absent"))
    elif not any(c.valid and c.provenance == "code" for c in cr.citations):
        missing.append("no valid code citation")
    elif cr.evidence_relevance != "relevant":
        missing.append("the cited lines do not show this criterion being implemented (citation relevance: "
                       f"{cr.evidence_relevance})")
    if cr.reachability not in (REACH_REACHABLE, REACH_ENTRYPOINT):
        context.append("production reachability is unknown (no registration or caller found in the supplied files)")
    if cr.flag_state == FLAG_UNRESOLVED:
        context.append("the guarding feature flag's production value cannot be established")
    if cr.test_evidence not in ("executed_pass", "meaningful_unexecuted") and cr.runtime_evidence != "pass":
        missing.append("no meaningful test or authorised runtime check exercises this criterion"
                       + (" (matching tests are ineffective)" if cr.test_evidence == "ineffective" else ""))
    if any(f.kind == "external_delegation" for f in linked_findings):
        context.append("the behaviour is delegated to an external package whose code was not inspected")
    majors = [f for f in linked_findings if f.kind in MAJOR_IN_LINKED]
    for f in majors:
        missing.append(f"[{f.kind}] {f.detail}")
    if cr.ai_assessment in ("partial", "contradicted", "insufficient"):
        missing.append(f"AI entailment check: {cr.ai_assessment}")
    if missing or context:
        cr.status = "unproven"
        cr.only_context_missing = bool(context) and not missing
        cr.gaps.extend(f"{ob.text}: {m}" for m in missing + context)
    else:
        cr.status = "satisfied"


def decide(*, criteria: list[CriterionResult], findings: list[Finding], unverifiable_reason: str | None,
           diff_empty: bool, diff_complete: bool, history_nonempty: bool, has_claims: bool,
           failed_stages: list[str], security_critical: bool, critical_reasons: list[str], ai_required: bool,
           ai_errors: list[str], runtime_blocked: bool, unparsed_changes: bool,
           any_runtime_pass: bool) -> tuple[str, str, list[str], str | None, list[str]]:
    """Return (status, confidence, trace, abstention_reason, review_reasons)."""
    trace: list[str] = []
    review: list[str] = []
    mandatory = [c for c in criteria if c.obligation.mandatory and c.obligation.checkable]
    change_wide = [f for f in findings if f.kind in CHANGE_WIDE_BLOCKING]
    injection = [f for f in findings if f.kind == "prompt_injection"]
    if injection:
        review.append(f"{len(injection)} instruction-like text(s) aimed at reviewers/AI found in untrusted input.")
    if any(c.obligation.derived for c in criteria):
        review.append("Acceptance criteria were derived by the engine from the description; confirm them.")

    # V0 — analysis failures never fall through to approval.
    if failed_stages:
        trace.append("V0:stage_failure:" + ",".join(failed_stages))
        review.append(f"Analysis stage(s) failed: {', '.join(failed_stages)}.")
        if any(c.status == "contradicted" for c in mandatory):
            trace.append("V0a:contradiction_found_before_failure")
            return "contradicted", "medium", trace, None, review
        return "blocked", "low", trace, f"Verification could not complete: {', '.join(failed_stages)} failed.", review

    # V1 — checkability
    if unverifiable_reason:
        trace.append("V1:unverifiable")
        review.append("Requirement needs concrete acceptance criteria.")
        return "unverifiable", "high", trace, unverifiable_reason, review

    # V2 — nothing changed
    if diff_empty:
        if not history_nonempty:
            trace.append("V2a:no_history")
            return "inconclusive", "low", trace, "No indexed history; absence of an implementation cannot be established.", review
        if not diff_complete:
            trace.append("V2b:diff_unavailable")
            return "inconclusive", "low", trace, "The change's diff is unavailable.", review
        trace.append("V2c:no_code_change" + (":claims_only" if has_claims else ""))
        if has_claims:
            review.append("Commit/PR text claims work that no code change contains.")
        return "missing", "high", trace, None, review

    # V3 — contradictions (every one disclosed by the caller)
    contradicted = [c for c in mandatory if c.status == "contradicted"]
    if contradicted:
        trace.append(f"V3:criteria_contradicted:{[c.obligation.index for c in contradicted]}")
        review.append("Contradiction(s) found; a human should confirm before rework is requested.")
        return "contradicted", "high", trace, None, review
    if change_wide and security_critical:
        trace.append("V3b:security_defect_in_change:" + ",".join(sorted({f.kind for f in change_wide})))
        review.append("Security-critical requirement and the change introduces a secret/injection defect.")
        return "contradicted", "high", trace, None, review

    # V4 — nothing implemented
    if mandatory and all(c.implementation == "none" for c in mandatory):
        if unparsed_changes or not diff_complete:
            trace.append("V4a:unparsed_or_incomplete_change")
            return ("inconclusive", "low", trace,
                    ("Changed code could not be parsed into definitions (or the diff is incomplete), so it cannot "
                     "be linked to any criterion."), review)
        trace.append("V4b:no_implementation_found")
        return "missing", "medium", trace, None, review

    # V5 — satisfied?
    satisfied = [c for c in mandatory if c.status == "satisfied"]
    if mandatory and len(satisfied) == len(mandatory) and not change_wide:
        if not diff_complete:
            trace.append("V5a:diff_incomplete")
            return "inconclusive", "low", trace, "Some commits' diffs were unavailable; the visible change may not be all of it.", review
        if ai_required and ai_errors:
            trace.append("V5b:ai_required_but_failed")
            return "blocked", "low", trace, "Required AI entailment stage failed: " + "; ".join(ai_errors[:2]), review
        strong_tests = all(c.test_evidence == "executed_pass" or c.runtime_evidence == "pass" for c in mandatory)
        if security_critical:
            if not strong_tests:
                trace.append("V5c:security_critical_needs_executed_evidence")
                review.append(f"Security-critical ({', '.join(critical_reasons)}): tests were not executed and no "
                              "authorised runtime check passed.")
                return "partial", "medium", trace, None, review
            if runtime_blocked and not any_runtime_pass:
                trace.append("V5d:security_critical_runtime_blocked")
                review.append("Security-critical runtime check was blocked.")
                return "partial", "medium", trace, None, review
            review.append(f"Security-critical ({', '.join(critical_reasons)}): verified verdicts require human "
                          "sign-off before they are relied on.")
        trace.append("V5:all_mandatory_criteria_satisfied")
        ai_confirmed = all(c.ai_assessment == "supported" for c in mandatory)
        confidence = "high" if strong_tests and (ai_confirmed or any_runtime_pass) else "medium"
        return "verified", confidence, trace, None, review

    # V6 — abstain when the only missing pieces are facts the engine could not see.
    if mandatory and all(c.status == "satisfied" or c.only_context_missing for c in mandatory) and \
            any(c.only_context_missing for c in mandatory):
        trace.append("V6:insufficient_repository_context")
        review.append("Load the full repository snapshot (routes, callers, configuration) to decide.")
        return ("inconclusive", "low", trace,
                ("Implementation and tests were found, but whether the code is wired into production (or "
                 "enabled) could not be established from the supplied repository content."), review)

    if runtime_blocked:
        review.append("A runtime check was blocked.")
    trace.append(f"V7:partial:{len(satisfied)}/{len(mandatory)}_criteria_satisfied")
    if security_critical:
        review.append("Security-critical requirement is only partially evidenced.")
    return "partial", "medium", trace, None, review


_LEVELS = ["none", "static", "test", "executed_test", "runtime"]


def criterion_evidence_level(cr: CriterionResult) -> str:
    """Strongest kind of evidence this criterion has. Levels are not interchangeable and are shown separately:
    static = relevant implementation found; test = a meaningful test exists but was not run; executed_test = that
    test ran and passed against the revision; runtime = an authorised check of the running application passed."""
    if cr.status in ("contradicted", "not_checkable"):
        return "none"
    if cr.runtime_evidence == "pass":
        return "runtime"
    has_code = cr.implementation == "strong" and cr.evidence_relevance == "relevant"
    if not has_code:
        return "none"
    if cr.test_evidence == "executed_pass":
        return "executed_test"
    if cr.test_evidence == "meaningful_unexecuted":
        return "test"
    return "static"


def requirement_evidence_level(criteria: list[CriterionResult]) -> str:
    """Weakest level across mandatory checkable criteria: a requirement is only as proven as its least-proven part."""
    for cr in criteria:
        cr.evidence_level = criterion_evidence_level(cr)
    mandatory = [c for c in criteria if c.obligation.mandatory and c.obligation.checkable]
    if not mandatory:
        return "none"
    return min((c.evidence_level for c in mandatory), key=_LEVELS.index)
