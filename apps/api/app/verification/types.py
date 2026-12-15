"""Data types shared by the v2 analysis modules and the verdict engine."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Evidence provenance classes, strongest first. Only the first three can support
# a "verified" verdict; claims (commit messages, AI summaries, docs) never do.
PROV_CODE = "code"            # added/changed source lines, located by path and line
PROV_TEST = "test"            # test block located by path and line
PROV_CONFIG = "config"        # configuration/flag definition
PROV_RUNTIME = "runtime"      # an authorised runtime observation with an artifact
PROV_CLAIM = "claim"          # commit message, AI summary, ticket text, README

PROOF_PROVENANCE = frozenset({PROV_CODE, PROV_TEST, PROV_CONFIG, PROV_RUNTIME})


@dataclass
class Line:
    path: str
    no: int | None       # line number in the new file, when the hunk header gave one
    text: str
    added: bool = True


@dataclass
class DiffFile:
    path: str
    role: str            # source | test | config | doc | generated | lock | other
    lines: list[Line] = field(default_factory=list)
    removed: list[Line] = field(default_factory=list)
    generated: bool = False


@dataclass
class ParsedDiff:
    files: list[DiffFile] = field(default_factory=list)
    truncated: bool = False         # the diff announces omitted files/hunks
    empty: bool = True
    annotations: list[str] = field(default_factory=list)  # non-diff text found inside the diff (never treated as code)


@dataclass
class Criterion:
    index: int
    text: str
    mandatory: bool = True
    derived: bool = False           # true when decomposed from the description, not given by the author
    checkable: bool = True
    outcome_cues: list[str] = field(default_factory=list)   # e.g. "reject": needs an error path
    literals: list[str] = field(default_factory=list)       # numbers/codes that must appear in code
    tokens: list[str] = field(default_factory=list)


@dataclass
class Citation:
    path: str
    line_start: int | None
    line_end: int | None
    snippet: str
    provenance: str
    valid: bool = True              # the cited text exists in the supplied material
    supports: bool | None = None    # the cited text carries the criterion's anchors (None = not assessed)


@dataclass
class Finding:
    kind: str            # stub | todo | unreachable | flag_off | tautological_test | mocked_subject | no_assertion |
                         # hardcoded_data | injection | unregistered_entrypoint | undeclared_dependency | ...
    severity: str        # blocking | major | minor | info
    path: str
    line: int | None
    text: str
    detail: str
    criterion_indexes: list[int] = field(default_factory=list)


@dataclass
class CriterionAssessment:
    criterion: Criterion
    grounding: str = "none"          # strong | weak | none
    test: str = "none"               # meaningful | weak | ineffective | none
    contradicted: bool = False
    citations: list[Citation] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    judge: str | None = None         # supported | partially_supported | contradicted | insufficient | None


@dataclass
class RuntimeObservation:
    criterion_index: int | None      # None = applies to the whole requirement
    result: str                      # pass | fail | blocked
    method: str
    artifact: str | None = None


@dataclass
class VerificationInput:
    title: str
    description: str = ""
    category: str = "general"
    acceptance_criteria: list[str] = field(default_factory=list)
    diff_text: str = ""
    repo_files: dict[str, str] = field(default_factory=dict)   # unchanged context: path -> content
    context_complete: bool = False   # True only when repo_files covers everything that could register/call the change
    claims: list[str] = field(default_factory=list)            # commit messages, summaries, ticket text: claims only
    runtime: list[RuntimeObservation] = field(default_factory=list)
    history_nonempty: bool = True


@dataclass
class VerdictV2:
    status: str                       # verified | partial | contradicted | missing | inconclusive | unverifiable
    confidence_band: str              # high | medium | low
    engine_version: str
    rule_trace: list[str] = field(default_factory=list)
    criteria: list[CriterionAssessment] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    needs_human_review: bool = False
    review_reasons: list[str] = field(default_factory=list)
    abstention_reason: str | None = None
    security_critical: bool = False
    critical_reasons: list[str] = field(default_factory=list)
    judge_used: bool = False
    judge_usage: dict[str, Any] = field(default_factory=dict)
    coverage: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        from dataclasses import asdict
        return asdict(self)
