"""Adapter bridging ProjectRequirement/Commit DB models to the v2 verification pipeline."""
from __future__ import annotations

from collections.abc import Callable

from app.assurance import VerificationResult
from app.db.models import Commit, EvidenceItem, ProjectRequirement, Ticket
from app.integrations.object_storage import get_raw_diff
from app.verification.ai_judge import JudgeFn
from app.verification.pipeline import verify_v2
from app.verification.types import RuntimeObservation, VerdictV2, VerificationInput


def verify_requirement_v2(
    requirement: ProjectRequirement,
    commits: list[Commit],
    evidence_items: list[EvidenceItem],
    tickets: list[Ticket],
    *,
    diff_loader: Callable[[str], str] = get_raw_diff,
    runtime: list[RuntimeObservation] | None = None,
    use_ai_judge: bool = False,
    judge_fn: JudgeFn | None = None,
) -> tuple[VerificationResult, VerdictV2]:
    """Run v2 verification over stored commit diffs and return (VerificationResult, VerdictV2)."""
    diff_chunks: list[str] = []
    missing_diffs = 0
    for c in commits[:25]:
        key = getattr(c, "raw_diff_object_key", None)
        if not key:
            missing_diffs += 1
            continue
        try:
            raw = diff_loader(key)
            if raw:
                diff_chunks.append(raw)
        except Exception:
            missing_diffs += 1

    diff_text = "\n".join(diff_chunks)
    if missing_diffs and not diff_text.strip():
        diff_text = f"(diff unavailable for {missing_diffs} commit(s))"

    claims = [c.message for c in commits if getattr(c, "message", None)]
    claims += [t.title for t in tickets if getattr(t, "title", None)]

    raw_ac = [str(x).strip() for x in (getattr(requirement, "acceptance_criteria", None) or []) if str(x).strip()]
    inp = VerificationInput(
        title=requirement.title,
        description=requirement.description or "",
        category=requirement.category or "general",
        acceptance_criteria=raw_ac,
        diff_text=diff_text,
        claims=claims,
        runtime=runtime or [],
        history_nonempty=bool(commits or evidence_items),
    )
    verdict = verify_v2(inp, use_ai_judge=use_ai_judge, judge_fn=judge_fn)

    # Compute transparent deterministic score for API backwards compatibility
    total_c = max(verdict.coverage.get("criteria_total", 0), 1)
    strong_c = verdict.coverage.get("criteria_strong_code", 0)
    tested_c = verdict.coverage.get("criteria_meaningful_test", 0)
    if verdict.status in ("missing", "unverifiable", "inconclusive", "contradicted"):
        score = 0
    else:
        score = round(100 * (strong_c + tested_c) / (2 * total_c))

    matched_files = sorted({cit.path for a in verdict.criteria for cit in a.citations if cit.path})[:25]
    method = "hybrid_v2" if verdict.judge_used else "static_diff_v2"
    rationale = (
        f"Engine {verdict.engine_version} ({', '.join(verdict.rule_trace)}): "
        f"{strong_c}/{verdict.coverage.get('criteria_total', 0)} criteria strongly grounded, "
        f"{tested_c}/{verdict.coverage.get('criteria_total', 0)} meaningfully tested, "
        f"{verdict.coverage.get('findings_blocking', 0)} blocking finding(s)."
    )
    if verdict.limitations:
        rationale += " " + " ".join(verdict.limitations)

    compat = VerificationResult(
        status=verdict.status,
        confidence_band=verdict.confidence_band,
        score=score,
        method=method,
        rationale=rationale,
        evidence_item_ids=[],
        matched_files=matched_files,
        gaps=verdict.gaps,
    )
    return compat, verdict
