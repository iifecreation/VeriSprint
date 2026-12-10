"""
Phase 3a Static Application Auditor:
Deterministic repository inspection over real commits, stored unified diffs,
EvidenceItems, and PullRequestReview history.

Detects:
  - Hardcoded live credentials / private keys in non-test diffs (`security_secret`, critical)
  - Placeholder, stub, mock, or hardcoded-data implementations in production files (`placeholder_mock`, high)
  - Flagged risk signals (`security_secret`, high)
  - Missing automated tests (`missing_tests`, medium)
  - Dead code and unresolved TODOs (`dead_code_todo`, medium)
  - Merged pull requests with zero recorded reviews (`unreviewed_pr`, medium)

Every finding explicitly carries `method="static_scan"`, file path, and recommendation.
"""
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from app.db.models import Commit, EvidenceItem, EvidenceKind, PullRequest
from app.integrations.object_storage import get_raw_diff

logger = logging.getLogger(__name__)

_TEST_OR_EXAMPLE_PATH = re.compile(
    r"(^|/)(tests?|__tests__|fixtures?|mocks?|examples?|spec)/|(\.test\.|\.spec\.|_test\.py$|\.example$)",
    re.IGNORECASE,
)

_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Live Stripe secret key", re.compile(r"\bsk_live_[A-Za-z0-9]{16,}\b")),
    ("GitHub personal access token", re.compile(r"\bgh[po]_[A-Za-z0-9]{20,}\b")),
    ("AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-api[0-9A-Za-z\-_]{16,}\b")),
    ("Private key material", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]

_PLACEHOLDER_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Unimplemented stub (NotImplementedError)", re.compile(r"\braise\s+NotImplementedError\b")),
    ("Unfinished implementation marker (TODO/FIXME)", re.compile(r"\b(?:TODO|FIXME)\s*[:\-]?\s*(?:implement|stub|placeholder|wire|replace|mock|fake)\b", re.IGNORECASE)),
    ("Placeholder / mock data in production code", re.compile(r"\b(?:hardcoded|dummy_data|fake_data|mock_response|lorem ipsum)\b", re.IGNORECASE)),
]


@dataclass
class StaticAuditFinding:
    severity: str  # critical | high | medium | low
    category: str  # security_secret | placeholder_mock | missing_tests | dead_code_todo | unreviewed_pr
    title: str
    description: str
    file_path: str | None
    evidence_ref: str | None
    recommendation: str
    method: str = "static_scan"


def _is_test_or_example(path: str | None) -> bool:
    return bool(path and _TEST_OR_EXAMPLE_PATH.search(path))


def scan_unified_diff(diff_text: str, commit_sha: str) -> list[StaticAuditFinding]:
    """Scan added lines in a unified diff for hardcoded secrets and placeholder/stub code."""
    findings: list[StaticAuditFinding] = []
    seen: set[tuple[str, str, str | None]] = set()
    current_file: str | None = None

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("+++ b/"):
            current_file = raw_line[6:].strip()
            continue
        if raw_line.startswith("+++ "):
            current_file = raw_line[4:].strip()
            continue
        if not raw_line.startswith("+") or raw_line.startswith("+++"):
            continue
        if _is_test_or_example(current_file):
            continue

        added = raw_line[1:]

        for label, pattern in _SECRET_PATTERNS:
            if pattern.search(added):
                key = ("security_secret", label, current_file)
                if key not in seen:
                    seen.add(key)
                    findings.append(
                        StaticAuditFinding(
                            severity="critical",
                            category="security_secret",
                            title=f"{label} committed in source",
                            description=f"Added line in commit {commit_sha[:7]} matched a {label.lower()} pattern.",
                            file_path=current_file,
                            evidence_ref=commit_sha[:7],
                            recommendation="Rotate the exposed credential immediately, remove it from git history, and load it from environment variables.",
                        )
                    )

        for label, pattern in _PLACEHOLDER_PATTERNS:
            if pattern.search(added):
                key = ("placeholder_mock", label, current_file)
                if key not in seen:
                    seen.add(key)
                    findings.append(
                        StaticAuditFinding(
                            severity="high",
                            category="placeholder_mock",
                            title=label,
                            description=f"Added line in commit {commit_sha[:7]} indicates placeholder or unimplemented production logic.",
                            file_path=current_file,
                            evidence_ref=commit_sha[:7],
                            recommendation="Replace placeholder/stub code with real implementation and add an integration test before release.",
                        )
                    )

    return findings


def run_static_repository_audit(
    commits: list[Commit],
    evidence_items: list[EvidenceItem],
    merged_prs: list[PullRequest],
    reviewed_pr_ids: set[UUID],
) -> list[StaticAuditFinding]:
    """Run all deterministic static application checks over indexed repository records."""
    findings: list[StaticAuditFinding] = []
    seen_keys: set[tuple[str, str | None, str]] = set()

    def _add(finding: StaticAuditFinding) -> None:
        dedup_key = (finding.category, finding.file_path, finding.title)
        if dedup_key not in seen_keys:
            seen_keys.add(dedup_key)
            findings.append(finding)

    # 1. Scan stored commit diffs (most recent 50 commits)
    for commit in commits[:50]:
        if not commit.raw_diff_object_key:
            continue
        try:
            diff_text = get_raw_diff(commit.raw_diff_object_key)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Skipping unreadable diff %s: %s", commit.raw_diff_object_key, exc)
            continue
        for f in scan_unified_diff(diff_text, commit.sha):
            _add(f)

    # 2. Aggregate structured EvidenceItem quality & risk signals
    files_with_tests = {
        e.file_path for e in evidence_items if e.kind == EvidenceKind.TEST_ADDED and e.file_path
    }
    for item in evidence_items:
        if _is_test_or_example(item.file_path):
            continue
        if item.kind == EvidenceKind.RISK:
            _add(
                StaticAuditFinding(
                    severity="high",
                    category="security_secret",
                    title="Code risk flagged in commit analysis",
                    description=item.description,
                    file_path=item.file_path,
                    evidence_ref=str(item.id)[:8],
                    recommendation="Review the flagged risk path, enforce authorization/validation checks, and add a regression test.",
                )
            )
        elif item.kind == EvidenceKind.TODO_FOUND:
            _add(
                StaticAuditFinding(
                    severity="medium",
                    category="dead_code_todo",
                    title="Unresolved TODO in production code",
                    description=item.description,
                    file_path=item.file_path,
                    evidence_ref=str(item.id)[:8],
                    recommendation="Complete the deferred implementation or convert it to a tracked requirement before sign-off.",
                )
            )
        elif item.kind == EvidenceKind.DEAD_CODE:
            _add(
                StaticAuditFinding(
                    severity="medium",
                    category="dead_code_todo",
                    title="Dead or unreachable code detected",
                    description=item.description,
                    file_path=item.file_path,
                    evidence_ref=str(item.id)[:8],
                    recommendation="Remove unused branches/handlers or wire them into the active application flow.",
                )
            )
        elif item.kind == EvidenceKind.TEST_MISSING and item.file_path not in files_with_tests:
            _add(
                StaticAuditFinding(
                    severity="medium",
                    category="missing_tests",
                    title="Implementation change lacks automated tests",
                    description=item.description,
                    file_path=item.file_path,
                    evidence_ref=str(item.id)[:8],
                    recommendation="Add unit or integration test coverage verifying both success and error paths.",
                )
            )

    # 3. Unreviewed merged pull requests
    unreviewed = [pr for pr in merged_prs if pr.id not in reviewed_pr_ids]
    if unreviewed:
        sample = ", ".join(f"#{pr.number}" for pr in unreviewed[:5])
        _add(
            StaticAuditFinding(
                severity="medium" if len(unreviewed) < 3 else "high",
                category="unreviewed_pr",
                title=f"{len(unreviewed)} merged PR(s) had no recorded code review",
                description=f"Merged pull requests without any GitHub review event: {sample}.",
                file_path=None,
                evidence_ref=f"{len(unreviewed)} PRs",
                recommendation="Require at least one independent human approval on protected branches before merging AI or contractor PRs.",
            )
        )

    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    findings.sort(key=lambda f: (severity_rank.get(f.severity, 9), f.category, f.file_path or ""))
    return findings


ReadinessStatus = Literal["not_ready", "needs_review", "ready_static_only", "ready_verified", "not_audited"]


def compute_readiness_status(
    findings: Sequence[object],
    *,
    has_been_audited: bool,
    has_runtime_audit: bool = False,
) -> ReadinessStatus:
    """Derive an honest readiness verdict without over-claiming runtime safety."""
    if not has_been_audited and not has_runtime_audit:
        return "not_audited"
    critical = sum(1 for f in findings if getattr(f, "severity", None) == "critical")
    high = sum(1 for f in findings if getattr(f, "severity", None) == "high")
    medium = sum(1 for f in findings if getattr(f, "severity", None) == "medium")
    if critical > 0 or high >= 2:
        return "not_ready"
    if high > 0 or medium > 0:
        return "needs_review"
    if has_been_audited and has_runtime_audit:
        return "ready_verified"
    return "ready_static_only"
