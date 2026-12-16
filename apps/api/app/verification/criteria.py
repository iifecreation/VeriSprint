"""Requirement decomposition, checkability detection, and security-critical classification."""
from __future__ import annotations

import re

from app.verification.textutil import GENERIC, OUTCOME_CUES, split_identifiers, stem, stems
from app.verification.types import Criterion

# Vague / subjective phrasing without measurable thresholds or concrete behaviour.
_SUBJECTIVE_RE = re.compile(
    r"\b(improve\s+(?:the\s+)?[\w\s-]{1,40}\s+experience|feel\s+faster|more\s+intuitive|better\s+ux|"
    r"cleaner\s+ui|nicer|smoother|modernize|polish|user[- ]friendly|easier\s+to\s+use|"
    r"delightful|seamless|performant\s+feel|look\s+better|should\s+be\s+more\s+\w+|"
    r"make\s+(?:it|this|that|things|everything|the\s+[\w\s-]{1,30}?)\s+(?:much\s+)?(?:better|nicer|cleaner|faster|good|great|awesome|modern|smarter))\b",
    re.IGNORECASE,
)

# Concrete measurable/observable signals that make a requirement testable even if
# the title also contains a broad verb like "improve".
_MEASURABLE_RE = re.compile(
    r"(\b\d+\s*(?:ms|s|sec|seconds?|min|minutes?|hours?|days?|mb|kb|gb|%|px|requests?|attempts?|retries?)\b|"
    r"\b(?:GET|POST|PUT|PATCH|DELETE)\s+/|\bHTTP\s*[1-5]\d\d\b|\b[45]\d\d\b|\b20[014]\b|\b30[1278]\b|"
    r"\b(?:returns?|rejects?|blocks?|creates?|deletes?|updates?|persists?|sends?|locks?|redirects?|hashes?|validates?|enforces?|verifies?|paginates?)\b)",
    re.IGNORECASE,
)

_LITERAL_RE = re.compile(
    r"(\b(?:GET|POST|PUT|PATCH|DELETE)\s+/[A-Za-z0-9_/:.-]+|\b[1-5]\d{2}\b|\b\d{2}:\d{2}\b|\b\d+(?:\.\d+)?\s*(?:%|ms|s|min|minutes?|hours?|days?|mb|kb|gb)\b)",
    re.IGNORECASE,
)

_SECURITY_CRITICAL_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("authentication / credentials", re.compile(r"\b(auth|login|signin|password|pin|bcrypt|argon2|oauth|saml|sso|oidc|jwt|session|mfa|totp|token|lockout|brute[- ]?force)\b", re.IGNORECASE)),
    ("authorization / access control / tenant isolation", re.compile(r"\b(rbac|role|roles|admin|editor|permission|policy|403|401|unauthorized|forbidden|tenant|isolation|cross[- ]?tenant|access\s+control)\b", re.IGNORECASE)),
    ("money movement / billing / payouts", re.compile(r"\b(payment|payout|checkout|coupon|discount|refund|billing|invoice|ledger|double[- ]?entry|debit|credit|transfer|stripe|paystack|subscription|charge|balance)\b", re.IGNORECASE)),
    ("secrets / cryptography / webhooks", re.compile(r"\b(secret|encrypt|decrypt|hmac|signature|webhook|private\s+key|csrf|xss|sql\s+injection|rate\s+limit)\b", re.IGNORECASE)),
    ("sensitive personal / medical data or data loss", re.compile(r"\b(pii|gdpr|hipaa|patient|prescription|medical|health|erase|erasure|delete\s+account|purge|backup|restore|retention)\b", re.IGNORECASE)),
]


def classify_security_critical(title: str, description: str, category: str, criteria: list[str]) -> tuple[bool, list[str]]:
    """Classify whether wrongly approving this requirement could cause security, financial, or data harm."""
    combined = " ".join([title, description, *criteria])
    reasons: list[str] = []
    if category.lower() in {"auth", "security", "billing"}:
        reasons.append(f"category={category.lower()}")
    for label, pat in _SECURITY_CRITICAL_RULES:
        if pat.search(combined):
            reasons.append(label)
    return (len(reasons) > 0, reasons)


def _extract_outcome_cues(text: str) -> list[str]:
    cues: set[str] = set()
    for w in split_identifiers(text):
        s = stem(w)
        if w in OUTCOME_CUES:
            cues.add(OUTCOME_CUES[w])
        elif s in OUTCOME_CUES:
            cues.add(OUTCOME_CUES[s])
    return sorted(cues)


def _extract_literals(text: str) -> list[str]:
    found = [m.group(1).strip() for m in _LITERAL_RE.finditer(text)]
    # Deduplicate preserving order
    out: list[str] = []
    for item in found:
        if item not in out:
            out.append(item)
    return out


def _is_checkable_criterion(text: str, *, has_explicit_criteria: bool) -> bool:
    cleaned = text.strip()
    if len(cleaned) < 6:
        return False
    toks = stems(cleaned) - GENERIC
    if not toks:
        return False
    # If the criterion is purely subjective and lacks any measurable/observable anchor,
    # it cannot be objectively verified from code.
    if _SUBJECTIVE_RE.search(cleaned) and not _MEASURABLE_RE.search(cleaned):
        return False
    if not has_explicit_criteria and _SUBJECTIVE_RE.search(cleaned):
        # When no acceptance criteria were supplied and the requirement text itself is subjective
        # with no concrete numbers/HTTP codes/endpoints, require human clarification.
        if not _LITERAL_RE.search(cleaned):
            return False
    return True


def decompose_criteria(
    title: str,
    description: str,
    acceptance_criteria: list[str] | None,
) -> tuple[list[Criterion], bool, str | None]:
    """Decompose a requirement into structured Criteria and assess checkability.

    Returns (criteria, is_verifiable, unverifiable_reason).
    """
    raw_ac = [str(c).strip() for c in (acceptance_criteria or []) if str(c).strip()]
    has_explicit = len(raw_ac) > 0

    combined_header = f"{title} {description}".strip()
    if not has_explicit:
        # Check if the requirement itself is subjective / lacks concrete testable criteria.
        if not stems(combined_header):
            return ([], False, "Requirement text contains no concrete technical terms to verify.")
        if _SUBJECTIVE_RE.search(combined_header) and not _MEASURABLE_RE.search(combined_header):
            return (
                [],
                False,
                "Requirement is subjective and has no measurable or testable acceptance criteria.",
            )
        # Also catch bare subjective phrases like "X should be more intuitive" or "Improve the X experience"
        # even if a domain noun appears in the description without concrete pass/fail rules.
        if _SUBJECTIVE_RE.search(title) and not _LITERAL_RE.search(combined_header):
            return (
                [],
                False,
                "Requirement title is subjective and no concrete acceptance criteria were provided.",
            )
        # Derive a single criterion from description or title.
        derived_text = description.strip() or title.strip()
        raw_ac = [derived_text]

    criteria: list[Criterion] = []
    checkable_count = 0
    for idx, text in enumerate(raw_ac):
        checkable = _is_checkable_criterion(text, has_explicit_criteria=has_explicit)
        if checkable:
            checkable_count += 1
        toks = sorted(stems(text) - GENERIC)
        criteria.append(
            Criterion(
                index=idx,
                text=text,
                mandatory=True,
                derived=not has_explicit,
                checkable=checkable,
                outcome_cues=_extract_outcome_cues(text),
                literals=_extract_literals(text),
                tokens=toks,
            )
        )

    if checkable_count == 0:
        return (
            criteria,
            False,
            "None of the supplied acceptance criteria are concrete or objectively testable from code.",
        )
    return (criteria, True, None)
