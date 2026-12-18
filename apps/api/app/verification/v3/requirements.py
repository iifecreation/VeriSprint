"""Requirement and acceptance-criterion decomposition, checkability and criticality."""
from __future__ import annotations

import re

from app.verification.v3.lang import GENERIC, stems
from app.verification.v3.model import Obligation

_SUBJECTIVE = re.compile(
    r"\b(?:improve[sd]?\s+(?:the\s+)?[\w\s-]{0,40}?(?:experience|ux|ui|usability|quality|performance|flow)|"
    r"feels?\s+(?:faster|snappier|smoother|better|nicer)|more\s+(?:intuitive|user[- ]friendly|modern|polished|elegant|"
    r"robust|reliable|scalable|readable|maintainable)|better\s+(?:ux|ui|experience|design)|cleaner|nicer|smoother|"
    r"modernis(?:e|ed)|moderniz(?:e|ed)|polish(?:ed)?|user[- ]friendly|easier\s+to\s+use|delightful|seamless|"
    r"look(?:s)?\s+(?:better|good|great|nice)|make\s+(?:it|this|that|things|everything|the\s+[\w\s-]{1,30}?)\s+"
    r"(?:much\s+)?(?:better|nicer|cleaner|faster|good|great|awesome|modern|smarter|simpler)|as\s+needed|"
    r"where\s+appropriate|best\s+practices?|industry[- ]standard|world[- ]class)\b",
    re.IGNORECASE,
)
_MEASURABLE = re.compile(
    r"(\b\d+(?:\.\d+)?\s*(?:ms|s|sec|seconds?|min|minutes?|hours?|days?|mb|kb|gb|%|px|requests?|attempts?|retries?|"
    r"items?|rows?|characters?|chars?)\b|\b(?:GET|POST|PUT|PATCH|DELETE)\s+/|\bHTTP\s*[1-5]\d\d\b|\b[1-5]\d\d\b|"
    r"\b(?:returns?|rejects?|blocks?|creates?|deletes?|removes?|updates?|persists?|stores?|saves?|sends?|emails?|"
    r"locks?|redirects?|hashe[sd]|validates?|enforces?|verif(?:y|ies)|paginates?|exports?|imports?|lists?|shows?|"
    r"displays?|hides?|disables?|enables?|logs?|records?|charges?|refunds?|denies|deny|prevents?|requires?|"
    r"expires?|limits?|sorts?|filters?|includes?|excludes?|quotes?|escapes?|encrypts?|notif(?:y|ies)|alerts?|"
    r"schedules?|retr(?:y|ies)|caches?|counts?|sums?|computes?|calculates?|reduces?|increases?|marks?|sets?|"
    r"assigns?|publish(?:es)?|archives?|restores?|uploads?|downloads?|generates?|matches|equals?)\b)",
    re.IGNORECASE,
)
_LITERAL = re.compile(r"(\b(?:GET|POST|PUT|PATCH|DELETE)\s+/[\w/:{}.\-]+|\b[1-5]\d{2}\b|\b\d{1,2}:\d{2}\b|"
                      r"\b\d+(?:\.\d+)?\s*(?:%|ms|s|sec|seconds?|min|minutes?|hours?|days?|mb|kb|gb)\b|`[^`]+`)",
                      re.IGNORECASE)
_NEGATIVE = re.compile(r"\b(?:reject\w*|den(?:y|ies|ied)|refus\w*|block\w*|forbid\w*|disallow\w*|prevent\w*|"
                       r"cannot|can't|must\s+not|not\s+(?:be\s+)?(?:allowed|visible|shown|accessible|repeated|sent|"
                       r"charged|created|possible)|never|invalid|expired?|unauthori[sz]ed|forbidden|40[0134]|409|422|"
                       r"429|error|fail\w*|lock(?:s|ed)?\s+out|lockout)\b", re.IGNORECASE)
# Problem statements, not obligations: reported sentiment says why work is wanted, not what must be true after it.
_BACKGROUND = re.compile(r"\b(?:users?|customers?|people|clients?|stakeholders?|teams?|we)\s+(?:have\s+)?"
                         r"(?:said|say|says|report\w*|complain\w*|mention\w*|feel|felt|find|found|think|thought|"
                         r"told\s+us)\b|\b(?:is|are|feels?|seems?)\s+(?:too\s+|very\s+|really\s+)?(?:frustrating|"
                         r"confusing|annoying|painful|clunky|awkward|slow|sluggish|hard\s+to\s+use)\b", re.IGNORECASE)
_UI = re.compile(r"\b(?:button|page|screen|modal|dialog|form|link|menu|tab|banner|toast|visible|display\w*|shows?|"
                 r"render\w*|click\w*|ui|component)\b", re.IGNORECASE)
_DATA = re.compile(r"\b(?:persist\w*|stor(?:e|ed|es)|sav(?:e|ed|es)|delet\w*|remov\w*|migrat\w*|column|table|record\w*|"
                   r"database|retain\w*|archiv\w*)\b", re.IGNORECASE)
_PERF = re.compile(r"\b(?:latency|p95|p99|throughput|within\s+\d|under\s+\d|\d+\s*ms|faster|performance)\b", re.IGNORECASE)

_CRITICAL: list[tuple[str, re.Pattern[str]]] = [
    ("authentication / credentials", re.compile(r"\b(?:auth\w*|log\s?in|sign\s?in|password|passcode|pin|bcrypt|argon2|"
                                                 r"oauth|saml|sso|oidc|jwt|session|mfa|2fa|totp|otp|token|lockout|"
                                                 r"brute[- ]?force|credential\w*)\b", re.IGNORECASE)),
    ("authorisation / access control / tenancy", re.compile(r"\b(?:rbac|roles?|admins?|permission\w*|polic(?:y|ies)|"
                                                             r"40[13]|unauthori[sz]ed|forbidden|tenant\w*|isolation|"
                                                             r"cross[- ]?tenant|access\s+control|owner\s+only|"
                                                             r"impersonat\w*)\b", re.IGNORECASE)),
    ("money movement / billing", re.compile(r"\b(?:payments?|payouts?|checkout|coupons?|discounts?|refunds?|billing|"
                                             r"invoices?|ledger|debit|credit|transfer|stripe|paystack|subscriptions?|"
                                             r"charg(?:e|es|ed|ing)|balance|price|pricing|seats?|wallet)\b", re.IGNORECASE)),
    ("secrets / cryptography / integrity", re.compile(r"\b(?:secrets?|encrypt\w*|decrypt\w*|hmac|signatures?|webhooks?|"
                                                       r"private\s+key|csrf|xss|sql\s+injection|rate[- ]?limit\w*|"
                                                       r"audit\s+log)\b", re.IGNORECASE)),
    ("personal / medical data, deletion or loss", re.compile(r"\b(?:pii|gdpr|hipaa|patients?|prescriptions?|medical|"
                                                              r"health|eras(?:e|ure)|delete\s+(?:account|user|data)|"
                                                              r"purge|backups?|restore|retention|personal\s+data)\b",
                                                              re.IGNORECASE)),
]


def classify_critical(text: str, category: str) -> list[str]:
    reasons = [f"category={category.lower()}"] if category.lower() in {"auth", "security", "billing", "privacy"} else []
    reasons += [label for label, pat in _CRITICAL if pat.search(text)]
    return reasons


def _checkable(text: str) -> bool:
    toks = stems(text) - GENERIC
    if len(text.strip()) < 6 or not toks:
        return False
    if _SUBJECTIVE.search(text) and not (_LITERAL.search(text) or re.search(r"\b\d", text)):
        return False
    return bool(_MEASURABLE.search(text) or _LITERAL.search(text) or len(toks) >= 3)


def _kind(text: str) -> str:
    if _PERF.search(text):
        return "performance"
    if _NEGATIVE.search(text):
        return "negative"
    if _DATA.search(text):
        return "data"
    if _UI.search(text):
        return "ui"
    return "behaviour"


def _split(items: list[str]) -> list[str]:
    out: list[str] = []
    for it in items:
        for part in re.split(r"\n+|;\s+|(?:^|\s)[-*•]\s+", it):
            part = part.strip(" -*•\t")
            if part:
                out.append(part)
    return out


def decompose(title: str, description: str, criteria: list[str], category: str) -> tuple[list[Obligation], str | None, list[str]]:
    """Return (obligations, unverifiable_reason, critical_reasons)."""
    explicit = _split([c for c in criteria if str(c).strip()])
    header = f"{title}. {description}".strip()
    critical_reasons = classify_critical(" ".join([title, description, *explicit]), category)
    derived = False
    if not explicit:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", description) if s.strip()]
        sentences = [s for s in sentences if not _BACKGROUND.search(s)]
        explicit = [s for s in sentences if _checkable(s)] or ([" ".join(sentences)] if sentences else [title])
        derived = True
        if _SUBJECTIVE.search(header) and not _LITERAL.search(header) and not any(_checkable(s) and not _SUBJECTIVE.search(s)
                                                                                     for s in explicit):
            return [], "Requirement is subjective and states no measurable or testable acceptance criteria.", critical_reasons
    obligations = []
    for i, text in enumerate(explicit):
        checkable = _checkable(text)
        literals = []
        for m in _LITERAL.finditer(text):
            lit = m.group(1).strip("`").strip()
            if lit not in literals:
                literals.append(lit)
        obligations.append(Obligation(
            index=i, text=text, derived=derived, checkable=checkable, kind=_kind(text),
            outcome_cues=["error"] if _kind(text) == "negative" else [], literals=literals,
            tokens=sorted(stems(text) - GENERIC), security_critical=bool(classify_critical(text, "general")),
        ))
    if not any(o.checkable for o in obligations):
        return obligations, "None of the acceptance criteria are concrete or objectively testable.", critical_reasons
    return obligations, None, critical_reasons
