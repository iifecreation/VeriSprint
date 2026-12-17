"""Engine v3 verdict rules (ADR-0008): exhaustive invariants over the deterministic decision table.

These enumerate every combination of the evidence dimensions rather than sampling, so a rule change
that lets any combination approve without full evidence fails here.
"""
from __future__ import annotations

import itertools

import pytest

from app.verification.v3.model import Citation, CriterionResult, Finding, Obligation
from app.verification.v3.verdict import BLOCKING_IN_LINKED, MAJOR_IN_LINKED, assess_criterion, decide

IMPL = ["strong", "partial", "none"]
REACH = ["reachable", "entrypoint", "test_only", "unreferenced", "unknown"]
FLAGS = ["none", "enabled", "disabled", "unresolved"]
TESTS = ["executed_pass", "meaningful_unexecuted", "ineffective", "failing", "none"]
RUNTIME = ["pass", "fail", "blocked", "none"]
AI = [None, "supported", "partial", "contradicted", "insufficient"]
CITE = [True, False]
RELEVANCE = ["relevant", "weak", "irrelevant"]


def _cr(impl, reach, flag, tests, runtime, ai, cite_valid, relevance="relevant") -> CriterionResult:
    cr = CriterionResult(obligation=Obligation(index=0, text="x does y", tokens=["x", "y"]), implementation=impl,
                         reachability=reach, flag_state=flag, test_evidence=tests, runtime_evidence=runtime,
                         ai_assessment=ai, evidence_relevance=relevance)
    cr.citations = [Citation(path="a.py", line_start=1, line_end=1, snippet="y()", provenance="code", valid=cite_valid)]
    return cr


ALL = list(itertools.product(IMPL, REACH, FLAGS, TESTS, RUNTIME, AI, CITE, RELEVANCE))


def test_satisfied_iff_every_condition_holds():
    for combo in ALL:
        cr = _cr(*combo)
        assess_criterion(cr, [])
        impl, reach, flag, tests, runtime, ai, cite, rel = combo
        expected = (impl == "strong" and cite and rel == "relevant" and reach in ("reachable", "entrypoint") and flag in ("none", "enabled")
                    and (tests in ("executed_pass", "meaningful_unexecuted") or runtime == "pass")
                    and tests != "failing" and runtime != "fail" and ai not in ("partial", "contradicted", "insufficient"))
        assert (cr.status == "satisfied") == expected, combo


def test_negative_evidence_always_contradicts():
    for combo in ALL:
        cr = _cr(*combo)
        assess_criterion(cr, [])
        _, reach, flag, tests, runtime, _, _, _ = combo
        if reach in ("test_only", "unreferenced") or flag == "disabled" or tests == "failing" or runtime == "fail":
            assert cr.status == "contradicted", combo


@pytest.mark.parametrize("kind", sorted(BLOCKING_IN_LINKED | MAJOR_IN_LINKED))
def test_defects_in_linked_code_prevent_satisfaction(kind):
    cr = _cr("strong", "reachable", "none", "executed_pass", "pass", "supported", True)
    assess_criterion(cr, [Finding(kind, "blocking" if kind in BLOCKING_IN_LINKED else "major", "a.py", 1, "d")])
    assert cr.status != "satisfied"
    if kind in BLOCKING_IN_LINKED:
        assert cr.status == "contradicted"


def _decide(criteria, **kw):
    args = {"findings": [], "unverifiable_reason": None, "diff_empty": False, "diff_complete": True,
            "history_nonempty": True, "has_claims": False, "failed_stages": [], "security_critical": False,
            "critical_reasons": [], "ai_required": False, "ai_errors": [], "runtime_blocked": False,
            "unparsed_changes": False, "any_runtime_pass": False}
    args.update(kw)
    return decide(criteria=criteria, **args)[0]


def _satisfied(executed=True):
    cr = _cr("strong", "reachable", "none", "executed_pass" if executed else "meaningful_unexecuted", "none", None, True)
    assess_criterion(cr, [])
    assert cr.status == "satisfied"
    return cr


def _unproven():
    cr = _cr("partial", "reachable", "none", "none", "none", None, True)
    assess_criterion(cr, [])
    return cr


def test_verified_requires_every_mandatory_criterion():
    assert _decide([_satisfied(), _satisfied()]) == "verified"
    assert _decide([_satisfied(), _unproven()]) != "verified"


@pytest.mark.parametrize("kw", [
    {"failed_stages": ["reachability"]},
    {"diff_complete": False},
    {"ai_required": True, "ai_errors": ["TimeoutError"]},
    {"findings": [Finding("hardcoded_secret", "blocking", "a.py", 1, "secret")]},
    {"findings": [Finding("sql_injection", "blocking", "a.py", 1, "sqli")]},
    {"unverifiable_reason": "vague"},
    {"diff_empty": True},
])
def test_conditions_that_forbid_approval(kw):
    assert _decide([_satisfied()], **kw) != "verified"


def test_security_critical_needs_executed_or_runtime_evidence():
    assert _decide([_satisfied(executed=False)], security_critical=True, critical_reasons=["auth"]) != "verified"
    assert _decide([_satisfied(executed=True)], security_critical=True, critical_reasons=["auth"]) == "verified"


def test_stage_failure_is_blocked_not_a_guess():
    assert _decide([_unproven()], failed_stages=["tests"]) == "blocked"


def test_evidence_levels_are_ordered_and_requirement_takes_the_weakest():
    from app.verification.v3.verdict import criterion_evidence_level, requirement_evidence_level
    cases = {("executed_pass", "pass"): "runtime", ("executed_pass", "none"): "executed_test",
             ("meaningful_unexecuted", "none"): "test", ("none", "none"): "static"}
    for (tests, runtime), level in cases.items():
        cr = _cr("strong", "reachable", "none", tests, runtime, None, True)
        assess_criterion(cr, [])
        assert criterion_evidence_level(cr) == level
    weak = _cr("strong", "reachable", "none", "executed_pass", "none", None, True, relevance="weak")
    assess_criterion(weak, [])
    assert criterion_evidence_level(weak) == "none"   # irrelevant citations never count as static evidence
    a = _cr("strong", "reachable", "none", "executed_pass", "none", None, True)
    b = _cr("strong", "reachable", "none", "meaningful_unexecuted", "none", None, True)
    for cr in (a, b):
        assess_criterion(cr, [])
    assert requirement_evidence_level([a, b]) == "test"
