"""Code-to-criterion grounding and provenance/entailment assessment."""
from __future__ import annotations

import re

from app.verification.static_checks import is_injection_text
from app.verification.textutil import is_comment, stems, strip_inline_comment
from app.verification.types import (
    PROV_CODE,
    PROV_CONFIG,
    Citation,
    Criterion,
    Finding,
    Line,
    ParsedDiff,
)

# Code constructs that express an error/rejection path.
_ERROR_CONSTRUCT_RE = re.compile(
    r"(\braise\b|\bthrow\b|\breturn\s+Err|\bHTTPException\b|\bValidationException\b|\b403\b|\b401\b|\b400\b|\b422\b|\b429\b|"
    r"\berror\b|\breject\b|\bdeny\b|\bforbidden\b|\bunauthorized\b|\bstatus\s*\(\s*4\d\d\s*\)|\babort\s*\(\s*4\d\d\s*\))",
    re.IGNORECASE,
)

# Stub lines never count as supporting code.
_NON_PROOF_CODE_RE = re.compile(
    r"(\braise\s+NotImplementedError\b|\bthrow\s+new\s+NotImplementedError\b|\bpass\s*$|\btodo!\s*\(\))",
    re.IGNORECASE,
)

# Domain synonym expansion (small, general software engineering equivalents —
# never case-specific rules) so e.g. "hashed" matches `bcrypt`/`argon2`/`sha256`,
# "locks" matches `locked_until`/`lockout`, "paginated" matches `cursor`/`offset`/`limit`.
_SYNONYMS: dict[str, set[str]] = {
    "hash": {"bcrypt", "argon2", "pbkdf2", "scrypt", "sha256", "digest"},
    "encrypt": {"aes", "fernet", "cipher", "kms", "decrypt"},
    "lock": {"locked", "lockout", "locked_until", "ban", "throttle"},
    "paginat": {"cursor", "offset", "limit", "page", "next_cursor"},
    "redirect": {"301", "302", "location", "redirect"},
    "expir": {"expires_at", "expired", "ttl", "exp"},
    "newest": {"desc", "-1", "reverse", "order_by"},
    "sort": {"order_by", "sort", "desc", "asc"},
    "limit": {"ratelimit", "throttle", "429", "quota", "max"},
    "publish": {"published", "published_at", "draft", "status"},
    "delete": {"destroy", "remove", "unlink", "purge", "erase"},
    "admin": {"role", "is_admin", "superuser", "staff"},
    "debit": {"amount", "entry", "entries", "ledger", "balance"},
    "credit": {"amount", "entry", "entries", "ledger", "balance"},
    "balanc": {"sum", "zero", "unbalanced", "equal"},
    "percent": {"percent", "rate", "discount", "100"},
}


def _expand_tokens(tokens: list[str]) -> set[str]:
    expanded = set(tokens)
    for t in tokens:
        for prefix, syns in _SYNONYMS.items():
            if t.startswith(prefix):
                expanded |= syns
    return expanded


def _literal_present(lit: str, code_corpus: str) -> bool:
    """Check if a concrete literal (e.g. HTTP code 301, 403, 02:00, GET /path) appears in code."""
    # Extract digits or path segment
    m_http = re.match(r"^(?:GET|POST|PUT|PATCH|DELETE)\s+(/\S+)$", lit, re.IGNORECASE)
    if m_http:
        # Match route path tokens (e.g. /vehicles/:id/trips -> trips)
        segs = [s for s in m_http.group(1).split("/") if s and not s.startswith((":", "{"))]
        return all(re.search(rf"\b{re.escape(seg)}\b", code_corpus, re.IGNORECASE) for seg in segs) if segs else True
    m_num = re.match(r"^(\d+)", lit)
    if m_num:
        return bool(re.search(rf"\b{re.escape(m_num.group(1))}\b", code_corpus))
    return lit.lower() in code_corpus.lower()


def ground_criteria(
    parsed: ParsedDiff,
    criteria: list[Criterion],
    findings: list[Finding],
) -> dict[int, tuple[str, list[Citation], list[str]]]:
    """Map each criterion to executable code lines in the diff and evaluate entailment.

    Returns dict[criterion.index, (grounding_level, citations, gaps)]
        grounding_level: "strong" | "weak" | "none"
    """
    unreachable_locs = {(f.path, f.line) for f in findings if f.kind in ("unreachable", "stub", "hardcoded_data")}
    todo_by_crit: dict[int, list[Finding]] = {}
    guard_by_crit: dict[int, list[Finding]] = {}
    for f in findings:
        if f.kind == "todo":
            for ci in f.criterion_indexes:
                todo_by_crit.setdefault(ci, []).append(f)
        elif f.kind in ("guard_order", "unreachable"):
            for ci in f.criterion_indexes:
                guard_by_crit.setdefault(ci, []).append(f)

    # Collect executable (non-comment, non-injection, non-stub, reachable) lines from source/config files
    exec_lines: list[tuple[str, str, Line]] = []  # (path, provenance, Line)
    for df in parsed.files:
        if df.role not in ("source", "config") or df.generated:
            continue
        prov = PROV_CONFIG if df.role == "config" else PROV_CODE
        for ln in df.lines:
            if not ln.text.strip() or is_comment(ln.text) or is_injection_text(ln.text):
                continue
            code_only = strip_inline_comment(ln.text).strip()
            if not code_only or _NON_PROOF_CODE_RE.search(code_only):
                continue
            if (df.path, ln.no) in unreachable_locs:
                continue
            exec_lines.append((df.path, prov, ln))

    full_code_corpus = "\n".join(strip_inline_comment(ln.text) for _, _, ln in exec_lines)
    results: dict[int, tuple[str, list[Citation], list[str]]] = {}

    for c in criteria:
        if not c.checkable:
            results[c.index] = ("none", [], [f"Criterion is not objectively checkable from code: {c.text}"])
            continue

        # If a TODO explicitly targets this criterion, it cannot be strongly grounded
        if c.index in todo_by_crit:
            f0 = todo_by_crit[c.index][0]
            results[c.index] = (
                "none",
                [],
                [f"Criterion is marked TODO in `{f0.path}` (line {f0.line}): {f0.detail}"],
            )
            continue

        # If a guard-ordering or unreachable-statement defect directly hits this criterion
        if c.index in guard_by_crit:
            f0 = guard_by_crit[c.index][0]
            results[c.index] = (
                "weak",
                [
                    Citation(
                        path=f0.path,
                        line_start=f0.line,
                        line_end=f0.line,
                        snippet=f0.text,
                        provenance=PROV_CODE,
                        valid=True,
                        supports=False,
                    )
                ],
                [f"Control-flow defect undermines criterion in `{f0.path}` (line {f0.line}): {f0.detail}"],
            )
            continue

        expanded = _expand_tokens(c.tokens)
        base_set = set(c.tokens)
        matched_lines: list[tuple[int, str, str, Line]] = []
        for path, prov, ln in exec_lines:
            code_only = strip_inline_comment(ln.text)
            hay = stems(f"{path} {code_only}")
            overlap = len(expanded & hay)
            exact_overlap = len(base_set & hay)
            if overlap >= 1:
                matched_lines.append((exact_overlap * 2 + overlap, path, prov, ln))

        if not matched_lines:
            results[c.index] = (
                "none",
                [],
                [f"No executable code lines in the diff implement: {c.text}"],
            )
            continue

        matched_lines.sort(key=lambda x: -x[0])
        top = matched_lines[:5]
        matched_corpus = "\n".join(strip_inline_comment(ln.text) for _, _, _, ln in top)
        matched_stems = stems(matched_corpus) | stems(" ".join(p for _, p, _, _ in top))

        # Entailment checks beyond token overlap:
        gaps: list[str] = []
        needs_error = "error" in c.outcome_cues
        has_error = bool(_ERROR_CONSTRUCT_RE.search(matched_corpus)) or bool(_ERROR_CONSTRUCT_RE.search(full_code_corpus))
        if needs_error and not has_error:
            gaps.append(f"Criterion expects rejection/error handling, but no error/exception path was found for: {c.text}")

        missing_literals = [lit for lit in c.literals if not _literal_present(lit, full_code_corpus)]
        if missing_literals:
            gaps.append(f"Expected literal(s) {missing_literals} not found in executable code for: {c.text}")

        # Coverage ratio of criterion tokens
        covered = len(expanded & matched_stems)
        min_needed = 1 if len(base_set) <= 2 else 2
        if covered < min_needed:
            gaps.append(f"Code lines only weakly match criterion terms ({covered}/{len(base_set)}): {c.text}")

        strong = len(gaps) == 0 and covered >= min_needed
        citations = [
            Citation(
                path=path,
                line_start=ln.no,
                line_end=ln.no,
                snippet=ln.text.strip()[:200],
                provenance=prov,
                valid=True,
                supports=strong,
            )
            for _, path, prov, ln in top[:3]
        ]
        results[c.index] = ("strong" if strong else "weak", citations, gaps)

    return results
