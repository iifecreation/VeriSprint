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

_EXTENDED_DIFF_PATTERNS: list[tuple[str, str, str, re.Pattern[str], str]] = [
    # (category, severity, title, pattern, recommendation)
    (
        "dead_ui_action",
        "medium",
        "No-op UI button or form handler",
        re.compile(r"(?:onClick|onSubmit)\s*=\s*\{\s*\([^)]*\)\s*=>\s*\{\s*\}\s*\}|href\s*=\s*['\"](?:#|javascript:void\(0\))['\"]"),
        "Wire the UI button, form, or link to a real state transition, API mutation, or valid route.",
    ),
    (
        "database_persistence",
        "high",
        "In-memory fake database store in production code",
        re.compile(r"\b(?:FAKE_DB|MOCK_DB|IN_MEMORY_DB|IN_MEMORY_STORE)\s*[:=]\s*[\{\[]"),
        "Persist state in Postgres via SQLAlchemy models and Alembic migrations instead of process memory.",
    ),
    (
        "security_vulnerability",
        "high",
        "Unsafe dynamic code execution or raw HTML injection",
        re.compile(r"\bdangerouslySetInnerHTML\b|\beval\s*\(|allow_origins\s*=\s*\[\s*['\"]\*['\"]\s*\]"),
        "Remove eval()/unsafe HTML injection and restrict CORS origins to explicit trusted domains.",
    ),
    (
        "security_vulnerability",
        "critical",
        "Potential SQL string interpolation",
        re.compile(r"(?:execute|text)\s*\(\s*f['\"](?:SELECT|INSERT|UPDATE|DELETE)\b", re.IGNORECASE),
        "Use parameterized SQLAlchemy queries or bound `:param` placeholders instead of f-strings.",
    ),
    (
        "env_config",
        "medium",
        "Hardcoded localhost or weak fallback secret in config",
        re.compile(r"(?:JWT_SECRET|SECRET_KEY)\s*=\s*['\"](?:secret|changeme|dev|test|default)['\"]", re.IGNORECASE),
        "Load secrets from environment variables and fail startup when production secrets are missing or weak.",
    ),
    (
        "deployment_readiness",
        "high",
        "Debug mode or TLS verification bypass enabled",
        re.compile(r"\bDEBUG\s*=\s*True\b|verify\s*=\s*False\b"),
        "Disable debug mode and enforce TLS certificate verification in deployed environments.",
    ),
    (
        "payment_integration",
        "high",
        "Stripe test key or unverified webhook secret placeholder",
        re.compile(r"\b(?:sk_test_|whsec_test_)[A-Za-z0-9]{12,}\b"),
        "Move payment keys to environment variables and verify Stripe/Paystack webhook signatures.",
    ),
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


# A04: a request handler whose added code only returns literal data. Markers are
# deliberately conservative: any database, network, queue or service call in the
# file's added lines means the handler does real work and is not flagged.
_HANDLER = re.compile(
    r"@(?:router|app|bp|blueprint|api)\.(?:get|post|put|patch|delete|route)\(|"
    r"\b(?:router|app)\.(?:get|post|put|patch|delete|all)\(\s*['\"]|"
    r"export\s+(?:async\s+)?function\s+(?:GET|POST|PUT|PATCH|DELETE)\b|"
    r"func\s+\w+\s*\([^)]*http\.ResponseWriter|"
    r"Route::(?:get|post|put|patch|delete)\(")
_EXEMPT_ROUTE = re.compile(r"['\"/](?:health|healthz|ping|ready|readyz|live|livez|version|status)['\"/]", re.I)
_DOES_WORK = re.compile(
    r"\bawait\b|\bsession\.[A-Za-z_]|\bdb\.[A-Za-z_]|\.query\(|\.execute\(|\.save\(|\.commit\(|\.objects\.|\bprisma\.[A-Za-z_]|"
    r"\.(?:create|insert|update|upsert|delete|destroy|find\w*|get_or_create)\(|\bfetch\(|\baxios\b|"
    r"\brequests\.[A-Za-z_]|\bhttpx\.[A-Za-z_]|\bstripe\.[A-Za-z_]|\bclient\.[A-Za-z_]|\bredis\.[A-Za-z_]|\.send\w*\(\s*[a-z_]|\.publish\(|\.enqueue\(|"
    r"\bService\b|_service\.|Service\.|\bRepository\b|_repo\.|\bopen\(|\bsubprocess\b", re.I)
_LITERAL_RESPONSE = re.compile(
    r"^\s*return\s*[\[{]|\bres(?:ponse)?\.(?:json|send)\(\s*[\[{]|NextResponse\.json\(\s*[\[{]|"
    r"\bjson\.NewEncoder\(w\)\.Encode\(\s*map|response\(\)->json\(\s*\[")
_CANNED_VALUE = re.compile(
    r"['\"](?:succeeded|success|ok|completed|approved|paid|sent|done|active)['\"]|"
    r"['\"][a-z]{2,6}_[A-Za-z0-9]{6,}['\"]|\bTrue\b|\btrue\b")
_COMMENT_LINE = re.compile(r"^\s*(?:#|//|/?\*|\"\"\"|'''|--)")
_PROVIDER_CLAIM = re.compile(r"\b(stripe|paypal|twilio|sendgrid|s3|email|sms|database|payment provider|webhook)\b", re.I)


def _fixed_response_findings(files: dict[str, list[tuple[int, str]]], commit_sha: str) -> list[StaticAuditFinding]:
    out = []
    for path, lines in files.items():
        text = [t for _, t in lines]
        code = [t for t in text if not _COMMENT_LINE.match(t)]
        if not any(_HANDLER.search(t) for t in code) or any(_DOES_WORK.search(t) for t in code):
            continue
        if any(_HANDLER.search(t) and _EXEMPT_ROUTE.search(t) for t in text):
            continue
        response_line = next((n for n, t in lines if _LITERAL_RESPONSE.search(t)), None)
        if response_line is None:
            continue
        body = [t for n, t in lines if n >= response_line][:12]
        if not any(_CANNED_VALUE.search(t) for t in body):
            continue
        claim = next((m.group(1) for t in text for m in [_PROVIDER_CLAIM.search(t)] if m), None)
        out.append(StaticAuditFinding(
            severity="high", category="placeholder_mock",
            title="Handler returns a fixed response without doing any work",
            description=(f"{path}:{response_line} returns literal data, and none of the {len(lines)} added line(s) in "
                         f"this file call a database, network, queue or service (commit {commit_sha[:7]})."
                         + (f" The code mentions {claim}, but never calls it." if claim else "")),
            file_path=path, evidence_ref=f"{commit_sha[:7]}:L{response_line}",
            recommendation="Implement the handler against the real dependency and add a test that fails when it returns canned data.",
        ))
    return out


_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def scan_unified_diff(diff_text: str, commit_sha: str) -> list[StaticAuditFinding]:
    """Scan added lines in a unified diff for hardcoded secrets and placeholder/stub code."""
    findings: list[StaticAuditFinding] = []
    seen: set[tuple[str, str, str | None]] = set()
    current_file: str | None = None
    added_by_file: dict[str, list[tuple[int, str]]] = {}
    new_line = 0

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("+++ b/"):
            current_file = raw_line[6:].strip()
            continue
        if raw_line.startswith("+++ "):
            current_file = raw_line[4:].strip()
            continue
        hunk = _HUNK.match(raw_line)
        if hunk:
            new_line = int(hunk.group(1))
            continue
        if raw_line.startswith(" "):
            new_line += 1
            continue
        if not raw_line.startswith("+") or raw_line.startswith("+++"):
            continue
        line_no, new_line = new_line, new_line + 1
        if _is_test_or_example(current_file):
            continue

        added = raw_line[1:]
        if current_file:
            added_by_file.setdefault(current_file, []).append((line_no, added))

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

        for category, severity, title, pattern, recommendation in _EXTENDED_DIFF_PATTERNS:
            if pattern.search(added):
                key = (category, title, current_file)
                if key not in seen:
                    seen.add(key)
                    findings.append(
                        StaticAuditFinding(
                            severity=severity,
                            category=category,
                            title=title,
                            description=f"Added line in commit {commit_sha[:7]} matched a {category.replace('_', ' ')} check.",
                            file_path=current_file,
                            evidence_ref=commit_sha[:7],
                            recommendation=recommendation,
                        )
                    )

    findings.extend(_fixed_response_findings(added_by_file, commit_sha))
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


@dataclass
class AuditDimensionScore:
    key: str
    label: str
    status: Literal["pass", "warning", "fail", "not_checked"]
    findings_count: int
    method: str
    summary: str


_AUDIT_DIMENSIONS: list[tuple[str, str, set[str], bool]] = [
    # (key, label, finding_categories, requires_runtime_for_full_check)
    ("frontend_pages", "Frontend Pages & Dashboards", {"runtime_error", "runtime_broken_route"}, True),
    ("backend_api", "Backend API Endpoints", {"runtime_error", "unauthenticated_route"}, False),
    ("buttons_forms", "Buttons, Forms & User Actions", {"dead_ui_action", "runtime_dead_form"}, False),
    ("auth_authorization", "Authentication & Authorization", {"runtime_auth_boundary", "unauthenticated_route"}, False),
    ("database_persistence", "Database & Persistence", {"database_persistence"}, False),
    ("placeholders_mocks", "Hardcoded, Mock & Placeholder Data", {"placeholder_mock"}, False),
    ("business_logic", "Business Logic & Completeness", {"dead_code_todo", "missing_tests"}, False),
    ("payment_integrations", "Payment Integrations", {"payment_integration"}, False),
    ("navigation_routes", "Navigation & Routes", {"runtime_broken_route", "dead_ui_action"}, True),
    ("security_vulnerabilities", "Security Vulnerabilities & Secrets", {"security_secret", "security_vulnerability", "runtime_security_header"}, False),
    ("env_configuration", "Environment Configurations", {"env_config"}, False),
    ("production_readiness", "Production Deployment Readiness", {"deployment_readiness", "unreviewed_pr", "runtime_error"}, False),
]


def build_audit_dimensions_scorecard(
    findings: Sequence[object],
    *,
    has_static_audit: bool,
    has_runtime_audit: bool,
) -> list[AuditDimensionScore]:
    """Build the 12-dimension Application Audit scorecard with honest static/runtime method labels."""
    dimensions: list[AuditDimensionScore] = []
    for key, label, categories, runtime_primary in _AUDIT_DIMENSIONS:
        matched = [f for f in findings if getattr(f, "category", None) in categories]
        has_crit_or_high = any(getattr(f, "severity", None) in {"critical", "high"} for f in matched)
        has_med_or_low = any(getattr(f, "severity", None) in {"medium", "low"} for f in matched)

        if matched:
            status: Literal["pass", "warning", "fail", "not_checked"] = "fail" if has_crit_or_high else "warning"
            method = (
                "static+runtime"
                if (has_static_audit and has_runtime_audit)
                else ("runtime_probe" if has_runtime_audit and not has_static_audit else "static_scan")
            )
            summary = f"{len(matched)} issue(s) flagged."
        elif runtime_primary and not has_runtime_audit:
            status = "not_checked"
            method = "pending_runtime"
            summary = "Run opt-in staging runtime probe to inspect live pages and links."
        elif not has_static_audit and not has_runtime_audit:
            status = "not_checked"
            method = "none"
            summary = "Run Static Audit or Runtime Probe to evaluate."
        else:
            status = "pass"
            method = "static+runtime" if (has_static_audit and has_runtime_audit) else "static_scan"
            summary = (
                "No issues detected across static and runtime checks."
                if (has_static_audit and has_runtime_audit)
                else "No static issues detected (runtime not tested)."
            )

        dimensions.append(
            AuditDimensionScore(
                key=key,
                label=label,
                status=status if not (matched and not has_crit_or_high and not has_med_or_low) else "warning",
                findings_count=len(matched),
                method=method,
                summary=summary,
            )
        )
    return dimensions
