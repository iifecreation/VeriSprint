"""End-to-end VeriSprint v2 hybrid verification pipeline."""
from __future__ import annotations

from app.verification.ai_judge import JudgeFn, JudgeOutcome, run_ai_judge
from app.verification.criteria import classify_security_critical, decompose_criteria
from app.verification.diff_parser import parse_unified_diff
from app.verification.grounding import ground_criteria
from app.verification.static_checks import run_static_checks
from app.verification.test_quality import analyze_tests
from app.verification.types import (
    PROV_TEST,
    Citation,
    CriterionAssessment,
    VerdictV2,
    VerificationInput,
)
from app.verification.verdict import compute_verdict


def verify_v2(
    inp: VerificationInput,
    *,
    use_ai_judge: bool = False,
    judge_fn: JudgeFn | None = None,
) -> VerdictV2:
    """Run the full deterministic + optional bounded-AI verification pipeline."""
    # 1. Decompose requirement & checkability + security classification
    criteria, is_verifiable, unverifiable_reason = decompose_criteria(
        inp.title, inp.description, inp.acceptance_criteria
    )
    sec_crit, crit_reasons = classify_security_critical(
        inp.title, inp.description, inp.category, [c.text for c in criteria]
    )

    # 2. Parse unified diff
    parsed = parse_unified_diff(inp.diff_text)

    # 3. Deterministic static analysis (stubs, TODOs, flags, reachability, wiring, injection, external delegation)
    criteria_tokens = [(c.index, set(c.tokens)) for c in criteria]
    static_findings = run_static_checks(
        parsed,
        repo_files=inp.repo_files,
        claims=inp.claims,
        criteria_tokens=criteria_tokens,
        context_complete=inp.context_complete,
    )

    # 4. Test quality & meaningful assertion analysis
    test_map, test_findings = analyze_tests(parsed, criteria)
    all_findings = static_findings + test_findings

    # 5. Code-to-criterion grounding & provenance/entailment
    ground_map = ground_criteria(parsed, criteria, all_findings)

    # 6. Optional bounded AI semantic reasoning (only when enabled, verifiable, and diff is non-empty)
    judge = JudgeOutcome(used=False)
    if use_ai_judge and is_verifiable and not parsed.empty:
        judge = run_ai_judge(
            title=inp.title,
            description=inp.description,
            criteria=criteria,
            diff_text=inp.diff_text,
            judge_fn=judge_fn,
        )

    # 7. Assemble per-criterion assessments
    assessments: list[CriterionAssessment] = []
    for c in criteria:
        g_level, g_cites, g_gaps = ground_map.get(c.index, ("none", [], []))
        t_status, t_blocks = test_map.get(c.index, ("none", []))
        cites = list(g_cites)
        gaps = list(g_gaps)
        for blk in t_blocks[:2]:
            cites.append(
                Citation(
                    path=blk.path,
                    line_start=blk.line_start,
                    line_end=blk.line_end,
                    snippet=blk.name[:200],
                    provenance=PROV_TEST,
                    valid=True,
                    supports=(blk.quality == "meaningful"),
                )
            )
        if t_status == "none":
            gaps.append(f"No automated test covers criterion: {c.text}")
        elif t_status == "ineffective":
            gaps.append(f"Matched test(s) for criterion are ineffective (tautological/mocked/no assertion): {c.text}")

        j_entry = judge.per_criterion.get(c.index)
        j_status = j_entry[0] if j_entry else None
        if j_entry and j_entry[0] in ("contradicted", "partially_supported", "insufficient") and j_entry[1]:
            gaps.append(f"AI judge ({j_entry[0]}): {j_entry[1]}")

        assessments.append(
            CriterionAssessment(
                criterion=c,
                grounding=g_level,
                test=t_status,
                contradicted=(j_status == "contradicted"),
                citations=cites,
                gaps=gaps,
                judge=j_status,
            )
        )

    # 8. Deterministic final verdict
    return compute_verdict(
        parsed=parsed,
        is_verifiable=is_verifiable,
        unverifiable_reason=unverifiable_reason,
        assessments=assessments,
        findings=all_findings,
        runtime=inp.runtime,
        security_critical=sec_crit,
        critical_reasons=crit_reasons,
        history_nonempty=inp.history_nonempty,
        has_claims=bool(inp.claims),
        judge=judge,
    )
