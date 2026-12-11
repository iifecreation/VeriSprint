"""
Phase 2 Software Delivery Assurance engine:
  1. Deterministic requirement extraction from PRDs, READMEs, checklists, and specs.
  2. Static evidence-backed verification matching each requirement against real
     repository commits, file paths, EvidenceItems, and linked Tickets.

Every verdict explicitly states its method (`static_evidence`) and concrete gaps
(e.g., missing test evidence, TODO/dead-code signals, or zero matched commits) —
never presenting static repository checks as runtime verification.
"""
import re
from dataclasses import dataclass, field

from app.db.models import Commit, EvidenceItem, EvidenceKind, ProjectRequirement, Ticket

# Evidence kinds that describe a *gap or risk* rather than implemented
# behaviour, so they never count as proof of implementation (ADR-0002).
_NON_PROOF_KINDS = frozenset({EvidenceKind.TEST_MISSING, EvidenceKind.TODO_FOUND, EvidenceKind.DEAD_CODE, EvidenceKind.RISK})

_STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "for", "to", "of", "in", "on", "with", "by", "as",
    "be", "is", "are", "was", "were", "that", "this", "it", "from", "at", "can",
    "must", "should", "could", "will", "via", "into", "their", "our", "your", "all",
    "any", "new", "add", "build", "create", "implement", "support", "allow", "enable",
    "feature", "system", "users", "user", "app", "application", "page", "endpoint",
})

_CATEGORY_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("auth", ("auth", "login", "oauth", "signup", "register", "registration", "password", "sso", "oidc", "scim", "jwt", "session", "rbac", "permission", "role")),
    ("billing", ("stripe", "paystack", "billing", "payment", "subscription", "checkout", "invoice", "refund", "trial", "plan", "pricing", "webhook")),
    ("security", ("security", "encrypt", "secret", "csrf", "xss", "rate limit", "audit", "isolation", "tenant", "token", "signature")),
    ("data", ("database", "postgres", "migration", "schema", "model", "redis", "queue", "export", "csv", "backup", "retention", "erase")),
    ("api", ("api", "endpoint", "router", "rest", "graphql", "mcp", "sync", "integration", "slack", "jira", "linear", "github")),
    ("ui", ("dashboard", "ui", "frontend", "modal", "form", "chart", "banner", "sidebar", "portal", "notification", "email")),
]


@dataclass
class ExtractedRequirement:
    key: str
    title: str
    description: str
    category: str
    priority: str = "must"
    source_ref: str = "SPEC"


@dataclass
class VerificationResult:
    status: str  # verified | partial | missing | unverifiable
    confidence_band: str  # high | medium | low
    score: int
    method: str = "static_evidence"
    rationale: str = ""
    evidence_item_ids: list[str] = field(default_factory=list)
    matched_files: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)


def infer_requirement_category(text: str) -> str:
    lower = text.lower()
    for category, keywords in _CATEGORY_KEYWORDS:
        if any(kw in lower for kw in keywords):
            return category
    return "general"


def infer_requirement_priority(text: str) -> str:
    lower = text.lower()
    if any(w in lower for w in ("optional", "nice to have", "could", "stretch", "future")):
        return "could"
    if any(w in lower for w in ("should", "recommended")):
        return "should"
    return "must"


_infer_category = infer_requirement_category
_infer_priority = infer_requirement_priority


def _tokenize(text: str) -> set[str]:
    raw = re.findall(r"[a-z0-9_]{3,}", text.lower())
    tokens: set[str] = set()
    for tok in raw:
        for part in tok.split("_"):
            if len(part) >= 3 and part not in _STOPWORDS:
                tokens.add(part)
    return tokens


def extract_requirements_from_spec(spec_markdown: str, *, start_index: int = 1) -> list[ExtractedRequirement]:
    """Parse markdown bullets, checklists, numbered lists, or headings into editable requirements."""
    if not spec_markdown or not spec_markdown.strip():
        return []

    items: list[tuple[str, str, str]] = []  # (title, description, source_ref)
    current_section = "SPEC"

    for raw_line in spec_markdown.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        heading_match = re.match(r"^#{1,4}\s+(.+)$", line)
        if heading_match:
            current_section = heading_match.group(1).strip()[:120]
            continue

        bullet_match = re.match(r"^(?:[-*+]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+)(.+)$", line)
        if bullet_match:
            body = bullet_match.group(1).strip()
            body = re.sub(r"\*\*(.+?)\*\*", r"\1", body)
            body = re.sub(r"`(.+?)`", r"\1", body)
            if len(body) < 4:
                continue
            if ":" in body and len(body.split(":", 1)[0]) <= 80:
                title, desc = body.split(":", 1)
                items.append((title.strip()[:240], desc.strip(), current_section))
            elif " — " in body and len(body.split(" — ", 1)[0]) <= 80:
                title, desc = body.split(" — ", 1)
                items.append((title.strip()[:240], desc.strip(), current_section))
            else:
                items.append((body[:240], body, current_section))

    # Fallback: if no bullet/numbered items were found, treat non-empty paragraphs as requirements.
    if not items:
        for para in re.split(r"\n\s*\n", spec_markdown.strip()):
            cleaned = " ".join(p.strip() for p in para.splitlines() if p.strip() and not p.strip().startswith("#"))
            if len(cleaned) >= 8:
                first_sentence = re.split(r"(?<=[.!?])\s+", cleaned, maxsplit=1)[0]
                items.append((first_sentence[:240], cleaned, current_section))

    seen_titles: set[str] = set()
    extracted: list[ExtractedRequirement] = []
    idx = start_index
    for title, desc, source_ref in items:
        norm = title.lower()
        if norm in seen_titles:
            continue
        seen_titles.add(norm)
        combined = f"{title} {desc}"
        extracted.append(
            ExtractedRequirement(
                key=f"REQ-{idx}",
                title=title,
                description=desc,
                category=_infer_category(combined),
                priority=_infer_priority(combined),
                source_ref=source_ref,
            )
        )
        idx += 1

    return extracted


def verify_requirement_against_evidence(
    requirement: ProjectRequirement,
    commits: list[Commit],
    evidence_items: list[EvidenceItem],
    tickets: list[Ticket],
) -> VerificationResult:
    """
    Deterministically match one requirement against repository commits,
    EvidenceItems, and Tickets. Never claims 'verified' without concrete
    implementation evidence; flags missing tests and TODO/dead-code risks.
    """
    req_tokens = _tokenize(f"{requirement.title} {requirement.description}")
    if not req_tokens:
        return VerificationResult(
            status="unverifiable",
            confidence_band="low",
            score=0,
            rationale="Requirement text has no concrete technical terms to match against repository evidence.",
            gaps=["Add concrete behavior, route, or component details to make this requirement verifiable."],
        )

    matched_evidence: list[EvidenceItem] = []
    matched_commits: list[Commit] = []
    matched_tickets: list[Ticket] = []
    matched_files: set[str] = set()
    matched_tokens_overall: set[str] = set()

    min_overlap = 1 if len(req_tokens) <= 2 else 2

    for item in evidence_items:
        hay_tokens = _tokenize(f"{item.description} {item.file_path or ''} {item.ticket_key or ''}")
        overlap = req_tokens & hay_tokens
        if len(overlap) >= min_overlap or (len(req_tokens) >= 3 and len(overlap) >= 1 and item.file_path and (req_tokens & _tokenize(item.file_path))):
            matched_evidence.append(item)
            matched_tokens_overall |= overlap
            if item.file_path:
                matched_files.add(item.file_path)

    for commit in commits:
        file_list = commit.touched_file_paths if isinstance(commit.touched_file_paths, list) else []
        hay_tokens = _tokenize(f"{commit.message} {' '.join(str(p) for p in file_list)} {commit.linked_ticket_key or ''}")
        overlap = req_tokens & hay_tokens
        if len(overlap) >= min_overlap:
            matched_commits.append(commit)
            matched_tokens_overall |= overlap
            for p in file_list:
                if _tokenize(str(p)) & req_tokens:
                    matched_files.add(str(p))

    for ticket in tickets:
        hay_tokens = _tokenize(f"{ticket.key} {ticket.title} {ticket.acceptance_criteria or ''}")
        overlap = req_tokens & hay_tokens
        if len(overlap) >= min_overlap:
            matched_tickets.append(ticket)
            matched_tokens_overall |= overlap

    if not matched_evidence and not matched_commits:
        return VerificationResult(
            status="missing",
            confidence_band="high" if (commits or evidence_items) else "low",
            score=0,
            rationale=(
                "No repository commits or evidence items matched this requirement "
                "(static repository check only — runtime behavior not executed)."
            ),
            gaps=[
                "No matching implementation commits or code evidence found in the indexed repository.",
                *(
                    ["Repository has no ingested commits yet — connect GitHub or trigger history backfill."]
                    if not commits and not evidence_items
                    else []
                ),
            ],
        )

    kinds = [e.kind for e in matched_evidence]
    # ADR-0002: commit messages and file names are the author's *claim*, not
    # proof. Only evidence items produced by analysing the diff count as proof
    # of implementation, and only a TEST_ADDED item counts as test evidence —
    # a file merely named `test_*.py` can be empty.
    proof_items = [e for e in matched_evidence if e.kind not in _NON_PROOF_KINDS]
    has_test_added = EvidenceKind.TEST_ADDED in kinds
    test_named_files_only = not has_test_added and any(
        "test" in f.lower() or "spec" in f.lower() for f in matched_files
    )
    has_test_missing = EvidenceKind.TEST_MISSING in kinds and not has_test_added
    has_todo_or_dead = EvidenceKind.TODO_FOUND in kinds or EvidenceKind.DEAD_CODE in kinds
    has_risk = EvidenceKind.RISK in kinds

    coverage_ratio = len(matched_tokens_overall) / max(1, len(req_tokens))
    score = 35
    score += min(30, int(coverage_ratio * 35))
    score += min(15, len(matched_evidence) * 5 + len(matched_commits) * 4)
    if has_test_added:
        score += 18
    if matched_tickets:
        score += 5
    if has_test_missing:
        score -= 15
    if has_todo_or_dead:
        score -= 22
    if has_risk:
        score -= 10
    score = max(0, min(100, score))

    gaps: list[str] = []
    if not proof_items:
        gaps.append(
            "Only commit messages or file names matched this requirement. Those are claims, not proof: "
            "no analysed code change was found that implements it."
        )
    if not has_test_added:
        gaps.append(
            "Test files were touched, but no analysed test change matched this requirement."
            if test_named_files_only
            else "No automated test evidence matched this requirement."
        )
    if has_todo_or_dead:
        gaps.append("Placeholder, TODO, or dead-code signal detected in matched evidence.")
    if has_risk:
        gaps.append("Risk signal flagged on matched implementation evidence.")
    if coverage_ratio < 0.5:
        gaps.append("Only a subset of requirement terms matched repository commits/files.")

    if not proof_items:
        # Claim-only match can never be verified, whatever the score says.
        score = min(score, 60)
    if score >= 75 and not has_todo_or_dead and proof_items:
        status = "verified"
        confidence_band = "high" if has_test_added and len(matched_files) > 0 else "medium"
    elif score >= 35:
        status = "partial"
        confidence_band = "medium" if matched_evidence else "low"
    else:
        status = "missing"
        confidence_band = "low"

    rationale = (
        f"Static evidence check matched {len(matched_commits)} commit(s), "
        f"{len(matched_evidence)} evidence item(s), and {len(matched_files)} file(s)"
        f"{' with test coverage' if has_test_added else ' without matched test coverage'}. "
        "Runtime execution was not tested."
    )

    return VerificationResult(
        status=status,
        confidence_band=confidence_band,
        score=score,
        method="static_evidence",
        rationale=rationale,
        evidence_item_ids=[str(e.id) for e in matched_evidence[:25]],
        matched_files=sorted(matched_files)[:25],
        gaps=gaps,
    )


_READINESS_LABELS: dict[str, str] = {
    "not_ready": "Not Ready",
    "needs_review": "Needs Review",
    "ready_static_only": "Static Checks Clear (Runtime Not Tested)",
    "ready_verified": "Static + Runtime Checks Clear",
    "not_audited": "Not Audited Yet",
}
