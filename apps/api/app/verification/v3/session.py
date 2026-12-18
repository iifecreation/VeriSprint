"""One change, analysed once, judged against many requirements (ADR-0014).

A project run verifies every requirement against the same diff and the same repository snapshot. Parsing the change,
reachability, flags, dependencies, wiring and the reading of tests do not depend on the requirement, so a run shares
them through an `AnalysisSession`. Rules that keep this a speed-up and nothing else:

  * A session belongs to one run and is dropped with it; nothing here outlives the run or crosses workspaces.
  * It holds one change. The exact diff text, the snapshot and the claims must all match, otherwise the analysis is
    rebuilt; there is no digest to collide and no expiry to get wrong.
  * An analysis with a failed stage is never kept, so a transient failure cannot spread to later requirements.
  * What is shared is read-only to the caller; anything the verdict changes (findings, limitations, stage records) is
    copied out per requirement.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, TypeVar

from app.verification.v3.model import Finding, RepoSnapshot, StageRecord, Symbol, VerificationBundle

if TYPE_CHECKING:
    from app.verification.v3.changes import ChangeSet, Workspace
    from app.verification.v3.flags import FlagState
    from app.verification.v3.reachability import CallResolver, ReachabilityResult
    from app.verification.v3.symbols import CodeIndex

T = TypeVar("T")


@dataclass
class ChangeAnalysis:
    """Everything the engine learns about a change before it looks at a requirement."""

    changes: ChangeSet
    ws: Workspace
    idx: CodeIndex
    changed: dict[str, Symbol]
    targets: list[Symbol]
    unparsed_changes: bool
    reach: ReachabilityResult
    flag_states: dict[str, FlagState]
    resolver: CallResolver
    closure: dict[str, set[str]]
    findings: list[Finding]
    limitations: list[str]
    stages: list[StageRecord]
    _lazy: dict[str, Any] = field(default_factory=dict, repr=False)

    def once(self, name: str, build: Callable[[], T]) -> T:
        """Requirement-independent preparation for a later stage, done inside that stage the first time it runs (so
        its time and any failure are recorded there). A build that raises is not remembered."""
        if name not in self._lazy:
            self._lazy[name] = build()
        return self._lazy[name]

    def own_findings(self) -> list[Finding]:
        return [replace(f, criterion_indexes=list(f.criterion_indexes)) for f in self.findings]


@dataclass
class AnalysisSession:
    built: int = 0
    reused: int = 0
    _diff: str | None = field(default=None, repr=False)
    _snapshot: RepoSnapshot | None = field(default=None, repr=False)
    _claims: tuple[str, ...] = field(default=(), repr=False)
    _held: ChangeAnalysis | None = field(default=None, repr=False)

    def get(self, bundle: VerificationBundle) -> ChangeAnalysis | None:
        if self._held is None or self._diff != bundle.diff_text or self._claims != tuple(bundle.claims):
            return None
        if self._snapshot is not bundle.snapshot and self._snapshot != bundle.snapshot:
            return None
        self.reused += 1
        return self._held

    def put(self, bundle: VerificationBundle, analysis: ChangeAnalysis) -> None:
        self.built += 1
        if any(not s.ok for s in analysis.stages):
            return
        self._diff, self._snapshot, self._claims = bundle.diff_text, bundle.snapshot, tuple(bundle.claims)
        self._held = analysis
