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
from datetime import datetime, timedelta, timezone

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
    status: str  # verified | partial | contradicted | missing | inconclusive | unverifiable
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


# Finding categories that, on a file implementing the requirement, show the
# work is not actually done (ADR-0002 "contradicting evidence").
_CONTRADICTING_FINDING_CATEGORIES = frozenset({"placeholder_mock", "dead_code_todo"})
_CONTRADICTING_KINDS = frozenset({EvidenceKind.TODO_FOUND, EvidenceKind.DEAD_CODE})


_DOC_SUFFIXES = (".md", ".mdx", ".rst", ".txt", ".adoc")
_DOC_NAMES = frozenset({"readme", "changelog", "license", "contributing", "authors"})


def _is_documentation(path: str) -> bool:
    """Docs describe the work; like commit messages they are claims, not proof."""
    p = path.lower()
    name = p.rsplit("/", 1)[-1].split(".", 1)[0]
    return p.endswith(_DOC_SUFFIXES) or name in _DOC_NAMES or p.startswith("docs/") or "/docs/" in p


def _min_overlap(tokens: set[str]) -> int:
    return 1 if len(tokens) <= 2 else 2


UNANALYSED_AFTER = timedelta(minutes=30)


def count_unanalysed(commits: list) -> int:
    """Commits whose analysis failed, or that have waited over 30 minutes for it (A06)."""
    cutoff = datetime.now(timezone.utc) - UNANALYSED_AFTER
    n = 0
    for c in commits:
        status = getattr(c, "status", "analyzed")
        created = getattr(c, "created_at", None)
        if status == "failed" or (status == "ingested" and created is not None and created < cutoff):
            n += 1
    return n


def verify_requirement_against_evidence(
    requirement: ProjectRequirement,
    commits: list[Commit],
    evidence_items: list[EvidenceItem],
    tickets: list[Ticket],
    findings: list | None = None,
    unanalysed_commits: int = 0,
) -> VerificationResult:
    """Rule-based verdict over cited evidence (ADR-0002).

    unanalysed_commits (A06): commits whose analysis failed or never ran, for
    example because no AI provider is configured. Absence can't be established
    while they exist, so "missing" becomes "inconclusive".

    Commit messages, file names, ticket text and documentation are claims and
    never count as proof. Proof is an analysed evidence item tied to a code
    file. Rules, in order:

    - unverifiable: the requirement has no concrete terms to check.
    - missing: nothing in the indexed history matches (the history is non-empty).
    - inconclusive: no history at all, or only claims matched.
    - contradicted: the only implementation evidence is a placeholder/TODO/
      dead-code signal (or an open finding of that kind on a matched file).
      With real proof alongside such a signal the result is partial at best.
    - verified: every acceptance criterion has proof and a test change matched.
    - partial: anything in between.

    The score is the share of checks passed, shown with its formula: one check
    per acceptance criterion (proof found) plus one for test evidence.
    """
    req_tokens = _tokenize(f"{requirement.title} {requirement.description}")
    if not req_tokens:
        return VerificationResult(
            status="unverifiable", confidence_band="low", score=0,
            rationale="Requirement text has no concrete technical terms to match against repository evidence.",
            gaps=["Add concrete behavior, route, or component details to make this requirement verifiable."],
        )

    min_overlap = _min_overlap(req_tokens)
    matched_evidence: list[EvidenceItem] = []
    matched_commits: list[Commit] = []
    matched_tickets: list[Ticket] = []
    matched_files: set[str] = set()
    for item in evidence_items:
        hay = _tokenize(f"{item.description} {item.file_path or ''} {item.ticket_key or ''}")
        overlap = req_tokens & hay
        if len(overlap) >= min_overlap or (
            len(req_tokens) >= 3 and overlap and item.file_path and (req_tokens & _tokenize(item.file_path))
        ):
            matched_evidence.append(item)
            if item.file_path:
                matched_files.add(item.file_path)
    for commit in commits:
        files = commit.touched_file_paths if isinstance(commit.touched_file_paths, list) else []
        hay = _tokenize(f"{commit.message} {' '.join(str(p) for p in files)} {commit.linked_ticket_key or ''}")
        if len(req_tokens & hay) >= min_overlap:
            matched_commits.append(commit)
    for ticket in tickets:
        hay = _tokenize(f"{ticket.key} {ticket.title} {ticket.acceptance_criteria or ''}")
        if len(req_tokens & hay) >= min_overlap:
            matched_tickets.append(ticket)

    evidence_ids = [str(e.id) for e in matched_evidence[:25]]
    if not matched_evidence and not matched_commits:
        if not commits and not evidence_items:
            return VerificationResult(
                status="inconclusive", confidence_band="low", score=0,
                rationale="The repository has no indexed history, so absence can't be established.",
                gaps=["Repository has no ingested commits yet — connect GitHub or trigger history backfill."],
            )
        if unanalysed_commits:
            return VerificationResult(
                status="inconclusive", confidence_band="low", score=0,
                rationale=(f"No analysed evidence matches, but {unanalysed_commits} of {len(commits)} commit(s) haven't "
                           "been analysed, so absence can't be established."),
                gaps=[f"{unanalysed_commits} commit(s) weren't analysed (analysis failed or never ran; check that the "
                      "AI analysis provider is configured), then re-run verification."],
            )
        return VerificationResult(
            status="missing", confidence_band="high", score=0,
            rationale=(f"None of the {len(commits)} indexed commit(s) or {len(evidence_items)} evidence item(s) "
                       "match this requirement (static repository check only — runtime behavior not executed)."),
            gaps=["No matching implementation commits or code evidence found in the indexed repository."],
        )

    proof = [e for e in matched_evidence
             if e.kind not in _NON_PROOF_KINDS and e.file_path and not _is_documentation(e.file_path)]
    tests = [e for e in proof if e.kind == EvidenceKind.TEST_ADDED]
    contradicting = [e for e in matched_evidence if e.kind in _CONTRADICTING_KINDS]
    contra_findings = [
        f for f in (findings or [])
        if getattr(f, "category", None) in _CONTRADICTING_FINDING_CATEGORIES
        and getattr(f, "severity", None) in ("critical", "high")
        and getattr(f, "file_path", None) in matched_files
    ]
    risks = [e for e in matched_evidence if e.kind == EvidenceKind.RISK]

    raw_criteria = [c for c in (getattr(requirement, "acceptance_criteria", None) or []) if str(c).strip()]
    criteria: list[tuple[str, set[str]]] = [(str(c), _tokenize(str(c))) for c in raw_criteria] or [
        (requirement.title, req_tokens)]
    unproven: list[str] = []
    untested: list[str] = []
    for text, tokens in criteria:
        if not tokens:
            unproven.append(text)
            continue
        need = _min_overlap(tokens)

        def hits(items: list[EvidenceItem], tokens: set[str] = tokens, need: int = need) -> bool:
            return any(len(tokens & _tokenize(f"{e.description} {e.file_path or ''}")) >= need for e in items)

        if not hits(proof):
            unproven.append(text)
        elif not hits(tests):
            untested.append(text)

    proven = len(criteria) - len(unproven)
    checks = len(criteria) + 1
    passed = proven + (1 if tests else 0)
    score = round(100 * passed / checks)
    formula = (f"Score {score} = checks passed / checks = {passed}/{checks} "
               f"({proven} of {len(criteria)} criteria with proof, test evidence {'found' if tests else 'not found'}).")

    gaps: list[str] = []
    if not proof:
        gaps.append("Only commit messages or file names matched this requirement. Those are claims, not proof: "
                    "no analysed code change was found that implements it.")
    for text in unproven if proof else []:
        gaps.append(f"No analysed code change proves: {text}")
    if not tests:
        test_named = any("test" in f.lower() or "spec" in f.lower() for c in matched_commits
                         for f in (c.touched_file_paths if isinstance(c.touched_file_paths, list) else []))
        gaps.append("Test files were touched, but no analysed test change matched this requirement."
                    if test_named else "No automated test evidence matched this requirement.")
    # A04: name each contradicting signal, with where it was found.
    for f in contra_findings[:5]:
        ref = getattr(f, "evidence_ref", None)
        gaps.append(f"Static finding ({getattr(f, 'severity', '')} {getattr(f, 'category', '')}) on {getattr(f, 'file_path', '')}"
                    f"{f' at {ref}' if ref else ''}: {getattr(f, 'title', '')}.")
    for e in contradicting[:5]:
        gaps.append(f"Evidence {e.kind.value} on {e.file_path or 'an unnamed file'}: {e.description}")
    if risks:
        gaps.append("Risk signal flagged on matched implementation evidence.")
    if unanalysed_commits:
        gaps.append(f"{unanalysed_commits} commit(s) weren't analysed (analysis failed or never ran), so evidence may be incomplete.")

    if (contradicting or contra_findings) and not proof:
        # The claimed implementation is itself a stub/placeholder.
        status, band = "contradicted", "high"
    elif contradicting or contra_findings:
        # Real work plus a placeholder for the rest: some of it is done, not all.
        status, band = "partial", "medium"
    elif not proof:
        status, band = "inconclusive", "low"
        score = 0
    elif not unproven and tests:
        status = "verified"
        band = "high" if not untested and not risks else "medium"
    else:
        status, band = "partial", "medium"

    rationale = (
        f"Static evidence check matched {len(matched_commits)} commit(s), {len(matched_evidence)} evidence item(s) "
        f"({len(proof)} counted as proof) and {len(matched_files)} file(s). {formula} Runtime execution was not tested."
    )
    return VerificationResult(
        status=status, confidence_band=band, score=score, method="static_evidence", rationale=rationale,
        evidence_item_ids=evidence_ids, matched_files=sorted(matched_files)[:25], gaps=gaps,
    )


_READINESS_LABELS: dict[str, str] = {
    "not_ready": "Not Ready",
    "needs_review": "Needs Review",
    "ready_static_only": "Static Checks Clear (Runtime Not Tested)",
    "ready_verified": "Static + Runtime Checks Clear",
    "not_audited": "Not Audited Yet",
}
