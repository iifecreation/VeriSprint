"""The one versioned contract for how a stored verdict is presented outside the engine (Phase 8, ADR-0013).

Every surface that reports verification results reads verdicts through this module:
- the REST API (`schemas.RequirementVerificationOut`, project coverage);
- the delivery overview;
- assurance report snapshots and shares;
- the human review queue;
- MCP tools;
- push-regression snapshots;
- Slack and webhook alerts.

Before it existed, these surfaces computed the same things separately and disagreed:
- **coverage:** verified + ½·partial in three places, verified only in another;
- **needs_human_review:** v3 only plus `blocked` in the API; any engine but not `blocked` in the queue; ignored by
  MCP;
- **latest verdict:** ties on `verified_at` were counted twice in the delivery overview.

Changing any definition here is a contract change: bump CONTRACT_VERSION. Consumers receive the version with every
payload, and history computed under an older version is recomputed from stored statuses, never compared as numbers.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from typing import Any

CONTRACT_VERSION = "1.0.0"
# Every engine is advisory until the blind holdout passes (ADR-0008); settings refuse any other value.
ENFORCEMENT = "advisory"

STATUSES = ("verified", "partial", "contradicted", "missing", "inconclusive", "unverifiable")
NOT_CHECKED = "not_checked"
# Stored statuses that mean "no applicable result": never run, or the requirement changed in a newer baseline.
_NOT_CHECKED_RAW = frozenset({"pending", "not_assessed", NOT_CHECKED})

STATUS_LABEL = {
    "verified": "Verified",
    "partial": "Partly implemented",
    "missing": "Not found",
    "contradicted": "Contradicted by the code",
    "inconclusive": "Inconclusive",
    "unverifiable": "Can't be verified from the code",
    NOT_CHECKED: "Not checked",
}

# What a `verified` rests on. Implementation verification (code, unexecuted tests) is never presented as behavioural
# verification (a test that ran, or the running application observed): ADR-0008, evidence levels.
VERIFIED_BASIS = {
    "runtime": ("behaviour", "Verified (behaviour observed)"),
    "executed_test": ("tested", "Verified (test executed)"),
    "test": ("implementation", "Verified (implementation only)"),
    "static": ("implementation", "Verified (implementation only)"),
    "none": ("implementation", "Verified (implementation only)"),
    "unassessed": ("ungraded", "Verified (evidence not graded)"),
}
BASIS_NOTE = {
    "behaviour": "behaviour observed in a running build",
    "tested": "a relevant test ran and passed; the running application was not observed",
    "implementation": "implementation found in the code; behaviour was not observed",
    "ungraded": "produced by an earlier engine that does not grade evidence; advisory and unvalidated",
}


def canonical_status(raw: str | None) -> str:
    """A stored status as the contract reports it. Anything unknown is `not_checked`, never `verified`."""
    if raw in STATUSES:
        return raw
    if raw == "blocked":          # v3 abstention when a stage failed: inconclusive to every consumer
        return "inconclusive"
    return NOT_CHECKED


def _details(row: Any) -> dict:
    d = getattr(row, "verdict_details_json", None)
    return d if isinstance(d, dict) else {}


def is_v3(row: Any) -> bool:
    return str(getattr(row, "engine_version", None) or "").startswith("3.")


@dataclass(frozen=True)
class VerdictView:
    contract_version: str
    status: str                      # canonical: one of STATUSES or not_checked
    status_label: str
    evidence_level: str | None       # runtime | executed_test | test | static | none | unassessed; None if not checked
    verified_basis: str | None       # behaviour | tested | implementation | ungraded; only for `verified`
    needs_human_review: bool
    review_reasons: list[str] = field(default_factory=list)
    requires_human_approval: bool = True
    engine_version: str | None = None
    method: str | None = None
    enforcement: str = ENFORCEMENT

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def view(row: Any | None) -> VerdictView:
    """How one stored RequirementVerification (or None: never checked) is presented everywhere."""
    status = canonical_status(getattr(row, "status", None)) if row is not None else NOT_CHECKED
    if row is None or status == NOT_CHECKED:
        return VerdictView(CONTRACT_VERSION, NOT_CHECKED, STATUS_LABEL[NOT_CHECKED], None, None,
                           needs_human_review=False, requires_human_approval=True,
                           engine_version=getattr(row, "engine_version", None), method=getattr(row, "method", None))
    d = _details(row)
    level = (d.get("evidence_level") or "none") if is_v3(row) else "unassessed"
    manual = getattr(row, "method", None) == "manual"
    # A manual verdict is a person's decision; an engine verdict needs review when the engine says so (any engine
    # that records it) or when it abstained because a stage failed.
    needs = not manual and (bool(d.get("needs_human_review")) or d.get("status") == "blocked")
    basis, label = (VERIFIED_BASIS.get(level, VERIFIED_BASIS["unassessed"]) if status == "verified"
                    else (None, STATUS_LABEL[status]))
    return VerdictView(
        CONTRACT_VERSION, status, label, level, basis, needs,
        review_reasons=[str(r) for r in (d.get("review_reasons") or [])][:10] if not manual else [],
        requires_human_approval=status != "verified" or needs,
        engine_version=getattr(row, "engine_version", None), method=getattr(row, "method", None))


def latest_by_requirement(rows: Iterable[Any]) -> dict[Any, Any]:
    """The newest verification per requirement. Ties on `verified_at` (one transaction) go to a manual verdict, then to
    the larger id, so every surface picks the same row and none counts a requirement twice."""
    best: dict[Any, Any] = {}
    for r in rows:
        cur = best.get(r.requirement_id)
        if cur is None or _order(r) > _order(cur):
            best[r.requirement_id] = r
    return best


def _order(r: Any) -> tuple:
    return (r.verified_at, getattr(r, "method", None) == "manual", str(r.id))


@dataclass(frozen=True)
class Coverage:
    contract_version: str
    total: int
    counts: dict[str, int]
    coverage_pct: float              # verified / total: a partial requirement is not verified, not half verified

    def as_dict(self) -> dict[str, Any]:
        return {"contract_version": self.contract_version, "total": self.total, **self.counts,
                "coverage_pct": self.coverage_pct}


def coverage(statuses: Iterable[str | None]) -> Coverage:
    """Coverage of a set of requirements, one entry per live requirement (None or pending/not_assessed: not checked)."""
    counts = {s: 0 for s in (*STATUSES, NOT_CHECKED)}
    total = 0
    for s in statuses:
        counts[canonical_status(s)] += 1
        total += 1
    pct = round(100.0 * counts["verified"] / total, 1) if total else 0.0
    return Coverage(CONTRACT_VERSION, total, counts, pct)
