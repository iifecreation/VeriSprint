"""Bridge from stored VeriSprint records to engine v3 (ADR-0008).

Inputs the engine is authorised to see: the requirement (title, description,
category, acceptance criteria), the code change (one combined diff from the
oldest to the newest commit when the repository is reachable, else the stored
per-commit diffs), post-change repository context, commit messages and ticket
titles as *claims only*, and authorised runtime observations. Never verdict
reviews, labels or previous verdicts.

Everything that touches GitHub is behind `RepoContextProvider` so tests and the
benchmark can supply files directly, and a provider failure degrades to an
incomplete snapshot (never to a fabricated one).
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.assurance import VerificationResult
from app.verification.v3.changes import parse_diff
from app.verification.v3.model import RepoSnapshot, RuntimeObservation, TestRunResult, Verdict, VerificationBundle
from app.verification.v3.pipeline import EngineOptions, verify

# v3 has one status the legacy API does not: `blocked` (analysis could not complete). Legacy readers see
# `inconclusive`, which is what blocked means to them; the v3 status is preserved in verdict_details_json.
LEGACY_STATUS = {"blocked": "inconclusive"}


class RepoContextProvider(Protocol):
    def combined_diff(self, base_sha: str, head_sha: str) -> str: ...
    def snapshot(self, head_sha: str, touched: list[str]) -> RepoSnapshot: ...


@dataclass
class GitHubContextProvider:
    installation_id: int
    repo_full_name: str
    max_files: int = 150
    archive_max_mb: int = 0          # 0: never read the whole repository from a tarball
    full_max_files: int = 0
    _cache: dict[tuple, Any] = field(default_factory=dict, repr=False)   # one project run reuses fetches

    def combined_diff(self, base_sha: str, head_sha: str) -> str:
        key = ("diff", base_sha, head_sha)
        if key not in self._cache:
            self._cache[key] = self._combined_diff(base_sha, head_sha)
        return self._cache[key]

    def snapshot(self, head_sha: str, touched: list[str]) -> RepoSnapshot:
        from app.verification.v3.snapshot_store import STORE, SnapshotIntegrityError

        key = ("snap", head_sha, tuple(sorted(touched)))
        if key not in self._cache:
            addr = (self.installation_id, self.repo_full_name, head_sha)
            held = STORE.get(addr)       # a whole-repository snapshot of this commit, from an earlier run
            if held is not None:
                self._cache[key] = held
            else:
                snap = self._snapshot(head_sha, touched)
                try:
                    snap = STORE.put(addr, snap)
                except SnapshotIntegrityError:
                    # Same commit, different content: use neither as proof of completeness.
                    snap = RepoSnapshot(files=snap.files, complete=False, all_paths=snap.all_paths,
                                        revision=snap.revision, manifest=snap.manifest)
                self._cache[key] = snap
        return self._cache[key]

    def _combined_diff(self, base_sha: str, head_sha: str) -> str:
        from app.integrations.github_client import format_file_patches, get_installation_client

        repo = get_installation_client(self.installation_id).get_repo(self.repo_full_name)
        oldest = repo.get_commit(base_sha)
        parent = oldest.parents[0].sha if oldest.parents else base_sha
        cmp = repo.compare(parent, head_sha)
        diff = format_file_patches(cmp.files)
        if len(cmp.files) >= 300:   # the compare API lists at most 300 files
            diff += "\n# diff truncated: compare API file limit reached"
        return diff

    def _snapshot(self, head_sha: str, touched: list[str]) -> RepoSnapshot:
        from app.verification.v3.context import github_snapshot

        return github_snapshot(self.installation_id, self.repo_full_name, head_sha, touched, self.max_files,
                               archive_max_mb=self.archive_max_mb, full_max_files=self.full_max_files)


@dataclass
class V3Run:
    result: VerificationResult
    verdict: Verdict
    latency_ms: int
    snapshot_complete: bool


def _stored_diffs(commits: list, diff_loader: Callable[[str], str]) -> tuple[str, bool]:
    chunks, complete = [], True
    for c in reversed(commits[:25]):            # oldest first
        key = getattr(c, "raw_diff_object_key", None)
        try:
            raw = diff_loader(key) if key else ""
        except Exception:  # noqa: BLE001 — an unreadable diff is recorded as an incomplete change set
            raw = ""
        if not raw.strip():
            complete = False
            continue
        chunks.append(raw)
    return "\n".join(chunks), complete


def build_bundle(requirement, commits: list, tickets: list, *, provider: RepoContextProvider | None,
                 diff_loader: Callable[[str], str], runtime: list[RuntimeObservation] | None = None,
                 history_nonempty: bool | None = None,
                 test_runs: list[TestRunResult] | None = None) -> VerificationBundle:
    """`commits` newest first (as the router loads them)."""
    diff_text, diff_complete = "", bool(commits)
    snapshot = RepoSnapshot(complete=False)
    if commits and provider is not None:
        head, base = commits[0].sha, commits[min(len(commits), 25) - 1].sha
        try:
            diff_text = provider.combined_diff(base, head)
        except Exception:  # noqa: BLE001 — GitHub unavailable: fall back to stored diffs, snapshot incomplete
            diff_text = ""
        if diff_text.strip():
            touched = [f.path for f in parse_diff(diff_text).files]
            try:
                snapshot = provider.snapshot(head, touched)
            except Exception:  # noqa: BLE001 — absent context means unknown, never fabricated
                snapshot = RepoSnapshot(complete=False)
    if not diff_text.strip():
        diff_text, diff_complete = _stored_diffs(commits, diff_loader)
    if len(commits) > 25:
        diff_complete = False
    claims = [c.message for c in commits if getattr(c, "message", None)]
    claims += [t.title for t in tickets if getattr(t, "title", None)]
    criteria = [str(x).strip() for x in (getattr(requirement, "acceptance_criteria", None) or []) if str(x).strip()]
    return VerificationBundle(
        title=requirement.title,
        description=requirement.description or "",
        category=requirement.category or "general",
        acceptance_criteria=criteria,
        diff_text=diff_text,
        snapshot=snapshot,
        claims=claims,
        runtime=runtime or [],
        test_runs=test_runs or [],
        history_nonempty=bool(commits) if history_nonempty is None else history_nonempty,
        diff_complete=diff_complete,
    )


def to_legacy(verdict: Verdict) -> VerificationResult:
    mandatory = [c for c in verdict.criteria if c.obligation.mandatory and c.obligation.checkable]
    satisfied = sum(1 for c in mandatory if c.status == "satisfied")
    status = LEGACY_STATUS.get(verdict.status, verdict.status)
    score = round(100 * satisfied / len(mandatory)) if mandatory and status in ("verified", "partial") else 0
    matched = sorted({cit.path for c in verdict.criteria for cit in c.citations if cit.valid and cit.path})[:25]
    rationale = (f"Engine {verdict.engine_version} [{verdict.status}; advisory] ({', '.join(verdict.rule_trace)}): "
                 f"{satisfied}/{len(mandatory)} mandatory criteria satisfied with code, reachability and test "
                 f"evidence; {len(verdict.contradictions)} contradiction(s).")
    if verdict.abstention_reason:
        rationale += f" Abstained: {verdict.abstention_reason}."
    if verdict.limitations:
        rationale += " " + " ".join(verdict.limitations)
    return VerificationResult(
        status=status,
        confidence_band=verdict.confidence,
        score=score,
        method="evidence_v3_ai" if verdict.ai.used else "evidence_v3",
        rationale=rationale[:4000],
        evidence_item_ids=[],
        matched_files=matched,
        gaps=(verdict.contradictions + verdict.gaps)[:50],
    )


def verify_requirement_v3(requirement, commits: list, tickets: list, *, provider: RepoContextProvider | None,
                          diff_loader: Callable[[str], str], options: EngineOptions | None = None,
                          runtime: list[RuntimeObservation] | None = None,
                          history_nonempty: bool | None = None,
                          test_runs: list[TestRunResult] | None = None) -> V3Run:
    t0 = time.perf_counter()
    bundle = build_bundle(requirement, commits, tickets, provider=provider, diff_loader=diff_loader,
                          runtime=runtime, history_nonempty=history_nonempty, test_runs=test_runs)
    verdict = verify(bundle, options or EngineOptions())
    latency = int((time.perf_counter() - t0) * 1000)
    return V3Run(to_legacy(verdict), verdict, latency, bundle.snapshot.complete)
