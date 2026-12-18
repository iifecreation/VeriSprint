"""Data model for verification engine v3 (ADR-0008).

Design rules encoded in these types:
- Every piece of evidence carries its provenance. Only code/test/config/runtime
  provenance can support a criterion; claims never can.
- Citation *validity* (the cited text exists where it says) and *entailment*
  (the cited text supports the criterion) are separate fields, assessed by
  separate components, and entailment records who assessed it.
- Reachability, flag state and test effectiveness are tri-state: unknown is a
  first-class answer and never counts as a pass.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from app.verification.v3.manifest import SnapshotManifest

# --- provenance -------------------------------------------------------------
PROV_CODE = "code"
PROV_TEST = "test"
PROV_CONFIG = "config"
PROV_RUNTIME = "runtime"
PROV_CLAIM = "claim"  # commit messages, PR text, AI summaries, README, diff narrative, comments
PROOF_PROVENANCE = frozenset({PROV_CODE, PROV_TEST, PROV_CONFIG, PROV_RUNTIME})

# --- verdict statuses -------------------------------------------------------
# `blocked` = a required verification step could not run (runtime blocked, an
# analysis stage failed, budget exhausted). It is an abstention, like
# inconclusive, but the cause is operational rather than missing evidence.
STATUSES = ("verified", "partial", "contradicted", "missing", "inconclusive", "blocked", "unverifiable")
ABSTENTIONS = frozenset({"inconclusive", "blocked", "unverifiable"})

# --- tri-state answers ------------------------------------------------------
REACH_REACHABLE = "reachable"      # a path from a registered production entry point was found
REACH_TEST_ONLY = "test_only"      # only tests reference it
REACH_UNREFERENCED = "unreferenced"  # nothing references it and the snapshot is complete
REACH_UNKNOWN = "unknown"          # no path found and the snapshot is incomplete
REACH_ENTRYPOINT = "entrypoint"    # the symbol itself is a registered entry point

FLAG_NONE = "none"                 # no flag guards the code
FLAG_ON = "enabled"
FLAG_OFF = "disabled"
FLAG_UNRESOLVED = "unresolved"


@dataclass
class RepoFile:
    path: str
    content: str
    complete: bool = True          # False when reconstructed from diff hunks only


@dataclass
class RepoSnapshot:
    """Post-change repository content the engine may read.

    `complete=True` asserts that every file that could register, call, configure
    or test the change is present (e.g. the whole repository was loaded). When
    False, absence of a caller means *unknown*, never *unreferenced*.
    """

    files: dict[str, str] = field(default_factory=dict)
    complete: bool = False
    all_paths: list[str] = field(default_factory=list)   # full tree listing, when known
    revision: str | None = None
    manifest: SnapshotManifest | None = None             # per-file record of what was and was not read


@dataclass
class TestRunResult:
    """An executed test outcome (e.g. parsed JUnit XML) supplied by CI."""

    name: str                       # test function name
    path: str | None
    outcome: str                    # passed | failed | skipped | error
    source: str = "ci"              # provenance of the run report


@dataclass
class RuntimeObservation:
    criterion_index: int | None      # None = whole requirement
    result: str                      # pass | fail | blocked
    method: str                      # e.g. "http_probe GET /api/coupons", "playwright"
    target: str | None = None        # URL / environment the check ran against
    authorized: bool = False         # target was confirmed by the workspace as a test environment
    artifact: str | None = None      # e.g. sha256 of a HAR/screenshot/log
    detail: str | None = None


@dataclass
class VerificationBundle:
    """Everything the engine is authorised to see. Never contains labels or reviewer notes."""

    title: str
    description: str = ""
    category: str = "general"
    acceptance_criteria: list[str] = field(default_factory=list)
    diff_text: str = ""
    snapshot: RepoSnapshot = field(default_factory=RepoSnapshot)
    claims: list[str] = field(default_factory=list)
    test_runs: list[TestRunResult] = field(default_factory=list)
    runtime: list[RuntimeObservation] = field(default_factory=list)
    history_nonempty: bool = True
    diff_complete: bool = True       # False when the loader knows commits/diffs were missing or truncated


@dataclass
class Obligation:
    """One atomic, checkable acceptance criterion."""

    index: int
    text: str
    mandatory: bool = True
    derived: bool = False
    checkable: bool = True
    kind: str = "behaviour"          # behaviour | negative | data | ui | config | performance
    outcome_cues: list[str] = field(default_factory=list)
    literals: list[str] = field(default_factory=list)
    tokens: list[str] = field(default_factory=list)
    security_critical: bool = False


@dataclass
class Symbol:
    name: str
    path: str
    start: int
    end: int
    kind: str                        # function | method | class | component | module
    language: str
    is_test: bool = False
    decorators: list[str] = field(default_factory=list)
    calls: set[str] = field(default_factory=set)
    body: str = ""
    params: list[str] = field(default_factory=list)
    parent: str | None = None
    exported: bool = False
    # Receiver typing (ADR-0008, "method calls"): member name -> what the receiver was inferred to be at each use.
    # A class name, UNTYPED ("?": unknown receiver, so name-only matching applies) or FUNCTION_REF ("<fn>": a bare
    # name or a module attribute, i.e. a function rather than a method).
    receiver_types: dict[str, set[str]] = field(default_factory=dict)
    bases: list[str] = field(default_factory=list)     # classes: declared base classes / implemented interfaces

    @property
    def key(self) -> str:
        return f"{self.path}::{self.name}@{self.start}"


@dataclass
class Citation:
    path: str
    line_start: int
    line_end: int
    snippet: str
    provenance: str
    symbol: str | None = None
    changed: bool = True             # inside lines added by this change
    valid: bool | None = None        # set by provenance.check_citations, independently of the producer
    entailment: str = "unassessed"   # supports | partial | does_not_support | unassessed
    entailment_by: str | None = None  # deterministic | ai | human
    notes: list[str] = field(default_factory=list)
    role: str = "implementation"     # implementation | reachability | test
    relevance: str | None = None     # relevant | weak | irrelevant — set by relevance.py, line-level, not by the linker
    relevance_reason: str = ""


@dataclass
class Finding:
    kind: str
    severity: str                    # blocking | major | minor | info
    path: str
    line: int | None
    detail: str
    text: str = ""
    symbol: str | None = None
    criterion_indexes: list[int] = field(default_factory=list)
    source: str = "static"           # static | tests | flags | reachability | deps | ai | runtime | ingest | pipeline


@dataclass
class TestAssessment:
    name: str
    path: str
    line: int
    quality: str                     # meaningful | tautological | mocked_subject | no_assertion | echo_assertion | skipped | no_subject_call
    exercised: list[str] = field(default_factory=list)   # production symbols called
    reason: str = ""
    executed: str | None = None      # passed | failed | skipped | error | flaky | None (not executed)


@dataclass
class CriterionResult:
    obligation: Obligation
    status: str = "unproven"         # satisfied | unproven | contradicted | not_checkable
    implementation: str = "none"     # strong | partial | none
    reachability: str = REACH_UNKNOWN
    flag_state: str = FLAG_NONE
    test_evidence: str = "none"      # executed_pass | meaningful_unexecuted | ineffective | failing | none
    runtime_evidence: str = "none"   # pass | fail | blocked | none
    ai_assessment: str | None = None  # supported | partial | contradicted | insufficient | None
    symbols: list[str] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    tests: list[TestAssessment] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    contradictions: list[str] = field(default_factory=list)
    only_context_missing: bool = False  # unproven solely because reachability/flag state could not be seen
    evidence_relevance: str = "unassessed"  # relevant | weak | irrelevant | unassessed (cited lines, taken together)
    evidence_level: str = "none"     # runtime | executed_test | test | static | none — strongest evidence attained


@dataclass
class StageRecord:
    name: str
    ok: bool
    ms: float
    error: str | None = None
    reused: bool = False             # taken from an earlier requirement of the same run (session.py); ms is then 0


@dataclass
class AIUsage:
    used: bool = False
    model: str = ""
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    errors: list[str] = field(default_factory=list)
    rejected_quotes: int = 0         # AI judgements discarded because their quote was not in the evidence
    cached: int = 0                  # judgements reused for byte-identical criterion and code (not billed again)
    skipped_budget: int = 0          # criteria the AI did not read because the budget could not cover the call


@dataclass
class Verdict:
    status: str
    confidence: str                  # high | medium | low
    engine_version: str
    rule_trace: list[str] = field(default_factory=list)
    criteria: list[CriterionResult] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    contradictions: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    abstention_reason: str | None = None
    needs_human_review: bool = False
    review_reasons: list[str] = field(default_factory=list)
    security_critical: bool = False
    critical_reasons: list[str] = field(default_factory=list)
    enforcement: str = "advisory"
    # Weakest evidence level across mandatory checkable criteria (runtime > executed_test > test > static > none).
    # A `verified` backed only by static code and unexecuted tests must never be presented like one backed by an
    # executed test or a runtime check.
    evidence_level: str = "none"
    ai: AIUsage = field(default_factory=AIUsage)
    stages: list[StageRecord] = field(default_factory=list)
    coverage: dict[str, Any] = field(default_factory=dict)
    # What this verdict was computed from (integrity.inputs_manifest): hashes and ids, never customer content.
    inputs: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """The stored form, sealed: `integrity` is a digest over everything else (integrity.seal)."""
        from app.verification.v3.integrity import SEAL_FIELD, seal
        d = asdict(self)
        d[SEAL_FIELD] = seal(d)
        return d
