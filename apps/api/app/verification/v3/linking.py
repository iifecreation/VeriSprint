"""Criterion-to-code linking and deterministic entailment checks.

Linking selects the production symbols most likely to implement an obligation.
Deterministic entailment then checks *constructs*, not just shared words:
required literals (status codes, thresholds, routes) must appear in the linked
code, negative obligations need a real rejection path, and enough of the
obligation's distinctive terms must be present in code (identifiers, not
comments or string prose). The result is at most "strong"; it is necessary but
never sufficient for a satisfied criterion (see verdict.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.verification.v3.changes import Workspace
from app.verification.v3.lang import is_comment_line, mask_strings, stems, strip_comment
from app.verification.v3.model import PROV_CODE, Citation, Obligation, Symbol
from app.verification.v3.symbols import CodeIndex

# General software-engineering equivalences. Never case-specific; reviewed in ADR-0008.
_SYNONYMS: dict[str, set[str]] = {
    "hash": {"bcrypt", "argon2", "pbkdf2", "scrypt", "sha256", "digest", "hashpw", "checkpw"},
    "encrypt": {"aes", "fernet", "cipher", "kms", "seal"},
    "lock": {"locked", "lockout", "locked_until", "throttle", "ban"},
    "paginat": {"cursor", "offset", "limit", "page", "next_cursor", "page_size"},
    "redirect": {"redirect", "location", "301", "302", "307", "308"},
    "expir": {"expires_at", "expired", "expiry", "ttl", "exp"},
    "sort": {"order_by", "sort", "desc", "asc", "orderby"},
    "newest": {"desc", "order_by", "reverse", "latest"},
    "delet": {"destroy", "remove", "unlink", "purge", "erase", "delete"},
    "remov": {"destroy", "remove", "unlink", "purge", "erase", "delete"},
    "admin": {"role", "is_admin", "superuser", "staff", "admin"},
    "permission": {"role", "policy", "authorize", "can", "gate", "ability"},
    "persist": {"save", "insert", "create", "commit", "add", "get_or_create", "upsert", "store"},
    "store": {"save", "insert", "create", "commit", "persist", "upsert"},
    "email": {"mail", "send_mail", "mailer", "smtp", "notify"},
    "notif": {"notify", "send", "push", "alert", "email", "mail"},
    "quot": {"escape", "quote", "quotechar", "quoting"},
    "export": {"csv", "download", "writer", "stream"},
    "rate": {"throttle", "ratelimit", "limiter", "429"},
    "schedul": {"cron", "schedule", "beat", "interval", "every"},
    "retr": {"retry", "backoff", "attempt", "attempts"},
    "percent": {"percent", "percentage", "rate", "100"},
    "total": {"total", "sum", "amount", "subtotal"},
    "visibl": {"filter", "where", "published", "public", "hidden"},
    "public": {"published", "anonymous", "guest", "public"},
}
# Operation verbs. When a criterion names an operation, sharing only its nouns (wishlist, product) is not evidence:
# the operation itself (remove/delete) or a recognised equivalent must appear in live code.
_ACTIONS = ("add", "remov", "delet", "creat", "updat", "edit", "send", "export", "import", "sort", "filter", "search",
            "upload", "download", "cancel", "refund", "archiv", "restor", "approv", "reject", "invit", "lock", "unlock",
            "record", "audit", "quot", "escap", "retr", "schedul", "hash", "encrypt", "decrypt", "paginat", "redirect",
            "persist", "store", "save", "renew", "revok", "publish", "unpublish", "hide", "notif",
            "sync", "merg", "dedup", "rotat", "throttl", "limit", "expir", "verif", "confirm", "reset")


def _action_terms(tokens: set[str]) -> set[str]:
    return {t for t in tokens if t.startswith(_ACTIONS)}


def _action_covered(action: str, code: set[str]) -> bool:
    root = next(a for a in _ACTIONS if action.startswith(a))
    accepted = expand([action]) | {action}
    return any(c.startswith(root) or c in accepted for c in code)


_ERROR_PATH = re.compile(r"\braise\b|\bthrow\b|\babort\s*\(|\bHTTPException\b|\bValidationError\b|\breturn\s+Err\b|"
                         r"\bstatus(?:_code)?\s*[=(:]\s*4\d\d|\bres\.status\s*\(\s*4\d\d|\bnew\s+\w*Exception\b|"
                         r"\bresponse\s*\(\s*[^)]*4\d\d|\bdeny\w*\s*\(|\bforbid\w*\s*\(|\b4\d\d\b|\berrors?\.add\b|"
                         r"\breturn\s+(?:False|false)\b|\breject\w*\s*\(|\bhttp\.Error\b|\bfail\w*\s*\(")


@dataclass
class Link:
    obligation: Obligation
    implementation: str                       # strong | partial | none
    symbols: list[Symbol] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    matched_terms: list[str] = field(default_factory=list)
    gap_kinds: set[str] = field(default_factory=set)   # terms | operation | literal | error_path
    dead_only: bool = False                            # terms are only present in code that never runs


def expand(tokens: list[str]) -> set[str]:
    out = set(tokens)
    for t in tokens:
        for prefix, syns in _SYNONYMS.items():
            if t.startswith(prefix):
                out |= {s for w in syns for s in stems(w)} | {w for w in syns if w.isdigit()}
    return out


def _code_stems(sym: Symbol, dead: set[int] | None = None) -> set[str]:
    """Stems of identifiers in executable code: comments removed, string *contents* removed."""
    raw = [strip_comment(ln, sym.language) for off, ln in enumerate(sym.body.splitlines())
           if not is_comment_line(ln) and (not dead or _line_no(sym, off) not in dead)]
    lines = [mask_strings(ln) for ln in raw]
    # Short string values are data (column names, event types, roles); prose strings are not evidence.
    short = [v for v in re.findall(r"['\"`]([^'\"`]{1,40})['\"`]", "\n".join(raw)) if len(v.split()) <= 3]
    return stems(" ".join(lines) + " " + sym.name + " " + " ".join(short))


def _line_no(sym: Symbol, offset: int) -> int:
    return sym.start + offset


def _string_values(sym: Symbol) -> str:
    return " ".join(re.findall(r"['\"`]([^'\"`]*)['\"`]", "\n".join(
        strip_comment(ln, sym.language) for ln in sym.body.splitlines() if not is_comment_line(ln))))


def _literal_in(lit: str, code: str) -> bool:
    m = re.match(r"^(?:GET|POST|PUT|PATCH|DELETE)\s+(/\S+)$", lit, re.IGNORECASE)
    if m:
        segs = [s for s in m.group(1).split("/") if s and not s.startswith((":", "{", "<", "["))]
        return all(re.search(rf"\b{re.escape(s)}\b", code, re.IGNORECASE) for s in segs)
    num = re.match(r"^(\d+(?:\.\d+)?)\s*(%|ms|s|sec|seconds?|min|minutes?|hours?|days?|mb|kb|gb)?$", lit, re.IGNORECASE)
    if num:
        value, unit = num.group(1), (num.group(2) or "").lower()
        if re.search(rf"(?<![\w.]){re.escape(value)}(?![\w.])", code):
            return True
        # unit conversions commonly used in code: 15 minutes -> 900 (s) / 900000 (ms) / timedelta(minutes=15)
        try:
            v = float(value)
        except ValueError:
            return False
        conv = {"min": 60, "minute": 60, "minutes": 60, "hour": 3600, "hours": 3600, "day": 86400, "days": 86400}
        if unit in conv:
            secs = int(v * conv[unit])
            return bool(re.search(rf"(?<![\w.])(?:{secs}|{secs * 1000})(?![\w.])", code))
        return False
    return lit.lower() in code.lower()


@dataclass
class Candidates:
    """The requirement-independent half of linking: which symbols may be linked, and the stems of their code."""

    prod_changed: list[Symbol]
    symbols: dict[str, Symbol]
    stems: dict[str, set[str]]


def prepare_candidates(ws: Workspace, idx: CodeIndex, changed: list[Symbol]) -> Candidates:
    prod_changed = [s for s in changed if not s.is_test]
    by_name: dict[str, list[Symbol]] = {}
    for s in idx.all_symbols():
        if not s.is_test and ws.files[s.path].role == "source":
            by_name.setdefault(s.name, []).append(s)
    # Candidates: changed symbols plus production symbols they call directly (one hop).
    candidates: dict[str, Symbol] = {s.key: s for s in prod_changed}
    for s in prod_changed:
        for name in sorted(s.calls):      # sorted: set order differs between processes and decides ties below
            for t in by_name.get(name, []):
                candidates.setdefault(t.key, t)
    return Candidates(prod_changed, candidates, {k: _code_stems(s) for k, s in candidates.items()})


def link_obligations(ws: Workspace, idx: CodeIndex, obligations: list[Obligation], changed: list[Symbol],
                     prepared: Candidates | None = None) -> dict[int, Link]:
    prepared = prepared or prepare_candidates(ws, idx, changed)
    prod_changed, candidates, cstems = prepared.prod_changed, prepared.symbols, prepared.stems
    out: dict[int, Link] = {}
    for ob in obligations:
        if not ob.checkable:
            out[ob.index] = Link(ob, "none", gaps=[f"Criterion is not objectively checkable: {ob.text}"])
            continue
        base = set(ob.tokens)
        wanted = expand(ob.tokens)
        scored = []
        for k, s in candidates.items():
            hit = wanted & cstems[k]
            exact = base & cstems[k]
            if hit:
                scored.append((len(exact) * 2 + len(hit) + (1 if s in prod_changed else 0), s, hit))
        if not scored:
            out[ob.index] = Link(ob, "none", gaps=[f"No production code in the change implements: {ob.text}"])
            continue
        scored.sort(key=lambda x: -x[0])
        top_score = scored[0][0]
        linked = [s for sc, s, _ in scored if sc >= max(2, top_score * 0.5)][:4] or [scored[0][1]]
        covered = set().union(*(cstems[s.key] for s in linked)) & wanted
        code_text = "\n".join(mask_strings(strip_comment(ln, s.language)) for s in linked for ln in s.body.splitlines()
                              if not is_comment_line(ln))
        literal_text = code_text + "\n" + " ".join(_string_values(s) for s in linked)
        gaps: list[str] = []
        distinct = base - {"user", "should", "must", "able", "when", "can"}
        need = 1 if len(distinct) <= 2 else min(3, max(2, round(len(distinct) * 0.4)))
        dead_lines = {k: set(idx.files[s.path].unreachable_lines) if s.path in idx.files else set() for k, s in
                      ((s.key, s) for s in linked)}
        live_covered = set().union(*(_code_stems(s, dead_lines[s.key]) for s in linked)) & wanted
        kinds: set[str] = set()
        dead_only = False
        if len(covered & expand(sorted(distinct))) >= need > len(live_covered & expand(sorted(distinct))):
            dead_only = True
            gaps.append(f"The code matching this criterion is unreachable (after an unconditional return/raise): {ob.text}")
        elif len(covered & expand(sorted(distinct))) < need:
            kinds.add("terms")
            gaps.append(f"Linked code shares too few of the criterion's terms ({sorted(covered)[:6]}) to show it "
                        f"implements: {ob.text}")
        else:
            # The operation must be performed by the change itself (or by a call it makes), not merely appear in
            # unchanged context such as a model's `on_delete=` argument.
            changed_linked = [s for s in linked if s in prod_changed]
            live = set().union(*(_code_stems(s, dead_lines[s.key]) for s in changed_linked))
            anywhere = set().union(*(_code_stems(s) for s in changed_linked))
            actions = _action_terms(distinct)
            if actions and not any(_action_covered(a, live) for a in actions):
                if any(_action_covered(a, anywhere) for a in actions):
                    dead_only = True
                    gaps.append(f"The code performing this criterion's operation ({sorted(actions)}) is unreachable "
                                f"(after an unconditional return/raise): {ob.text}")
                else:
                    kinds.add("operation")
                    gaps.append(f"Linked code shares the criterion's subjects but not its operation "
                                f"({sorted(actions)}): {ob.text}")
        missing = [lit for lit in ob.literals if not _literal_in(lit, literal_text)]
        if missing:
            kinds.add("literal")
            gaps.append(f"Required value(s) {missing} do not appear in the linked code for: {ob.text}")
        if ob.kind == "negative" and not _ERROR_PATH.search(code_text):
            kinds.add("error_path")
            gaps.append(f"Criterion requires a rejection/error path but the linked code has none: {ob.text}")
        implementation = "strong" if not gaps else "partial"
        cites: list[Citation] = []
        for s in linked[:3]:
            fv = ws.files[s.path]
            best: list[tuple[int, int]] = []
            for n in range(s.start, min(s.end, len(fv.lines)) + 1):
                ln = fv.line(n)
                if not ln.strip() or is_comment_line(ln):
                    continue
                code = mask_strings(strip_comment(ln, s.language))
                score = len(stems(code) & wanted) + (2 if ob.kind == "negative" and _ERROR_PATH.search(code) else 0) + \
                    sum(2 for lit in ob.literals if _literal_in(lit, strip_comment(ln, s.language)))
                if score:
                    best.append((score, n))
            best.sort(key=lambda x: (-x[0], x[1]))
            for _, n in best[:2]:
                cites.append(Citation(path=s.path, line_start=n, line_end=n, snippet=fv.line(n).strip()[:200],
                                      provenance=PROV_CODE, symbol=s.name, changed=n in fv.changed_lines))
        out[ob.index] = Link(ob, implementation, linked, cites, gaps, sorted(covered), kinds, dead_only)
    return out
