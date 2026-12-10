"""
Deterministic, auditable Confidence Score formula (Step 4).

Computes an integer score in [0, 100] strictly from stored `EvidenceItem`
records attached to a ticket:
  - No evidence items -> 0
  - Base score when at least one evidence item exists -> 50
  - `test_added`: +25 for the first test item, +5 per additional (cap +35)
  - `call_graph_change`: +15 if at least one integration/call-graph item exists
  - `test_missing`: -25 if a missing-test signal is recorded and *no* test
    was added for the ticket (a later commit adding tests resolves it)
  - `todo_found`: -10 each (cap -20)
  - `dead_code`: -5 each (cap -10)
  - `risk`: -5 each (cap -15) — reviewer notes are observations, not defects;
    weighting them heavily scored finished, tested work at ~50/100

`blend_with_claim_match` then averages this evidence score with the LLM's
0-100 judgment of whether the ticket's *claim* is met, when one is available.
Both numbers are kept in the rationale and audit record.
"""
from collections import Counter
from dataclasses import dataclass

from app.db.models import EvidenceItem, EvidenceKind


@dataclass(frozen=True)
class DeterministicConfidence:
    score: int
    rationale: str
    breakdown: dict[str, int]


def compute_deterministic_confidence(evidence_items: list[EvidenceItem]) -> DeterministicConfidence:
    if not evidence_items:
        return DeterministicConfidence(
            score=0,
            rationale="0/100 (deterministic formula): no commit or PR evidence items are linked to this ticket yet.",
            breakdown={"base": 0},
        )

    counts = Counter(item.kind for item in evidence_items)
    base = 50
    test_added_bonus = min(35, 25 + 5 * (counts[EvidenceKind.TEST_ADDED] - 1)) if counts[EvidenceKind.TEST_ADDED] else 0
    call_graph_bonus = 15 if counts[EvidenceKind.CALL_GRAPH_CHANGE] else 0
    test_missing_penalty = -25 if counts[EvidenceKind.TEST_MISSING] and not counts[EvidenceKind.TEST_ADDED] else 0
    todo_penalty = -min(20, 10 * counts[EvidenceKind.TODO_FOUND])
    dead_code_penalty = -min(10, 5 * counts[EvidenceKind.DEAD_CODE])
    risk_penalty = -min(15, 5 * counts[EvidenceKind.RISK])

    raw = (
        base
        + test_added_bonus
        + call_graph_bonus
        + test_missing_penalty
        + todo_penalty
        + dead_code_penalty
        + risk_penalty
    )
    score = max(0, min(100, raw))

    parts = [f"base {base}"]
    if test_added_bonus:
        parts.append(f"+{test_added_bonus} tests ({counts[EvidenceKind.TEST_ADDED]})")
    if call_graph_bonus:
        parts.append(f"+{call_graph_bonus} integration/call-graph")
    if test_missing_penalty:
        parts.append(f"{test_missing_penalty} missing tests")
    if todo_penalty:
        parts.append(f"{todo_penalty} TODOs ({counts[EvidenceKind.TODO_FOUND]})")
    if dead_code_penalty:
        parts.append(f"{dead_code_penalty} dead code ({counts[EvidenceKind.DEAD_CODE]})")
    if risk_penalty:
        parts.append(f"{risk_penalty} risks ({counts[EvidenceKind.RISK]})")

    rationale = f"{score}/100 via evidence formula ({', '.join(parts)})."
    return DeterministicConfidence(
        score=score,
        rationale=rationale,
        breakdown={
            "base": base,
            "test_added_bonus": test_added_bonus,
            "call_graph_bonus": call_graph_bonus,
            "test_missing_penalty": test_missing_penalty,
            "todo_penalty": todo_penalty,
            "dead_code_penalty": dead_code_penalty,
            "risk_penalty": risk_penalty,
        },
    )


def blend_with_claim_match(evidence: DeterministicConfidence, claim_match_score: int | None) -> tuple[int, str]:
    """Final score: the evidence formula alone, or — when the LLM judged
    whether the ticket's claim is met — the average of the two."""
    if claim_match_score is None or not evidence.breakdown.get("base"):
        return evidence.score, evidence.rationale
    claim = max(0, min(100, int(claim_match_score)))
    final = round((evidence.score + claim) / 2)
    return final, f"{final}/100 = average of evidence formula {evidence.score} and claim-match review {claim}. {evidence.rationale}"
