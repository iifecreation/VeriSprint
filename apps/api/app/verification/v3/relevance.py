"""Citation relevance: does the cited line address *this* criterion? (Separate from validity and from linking.)

`provenance.check_citations` answers "is this line really in the file?". The linker chooses symbols by how many
criterion terms a whole symbol shares. Neither answers whether the specific lines put forward as evidence do
what the criterion asks: a real line such as an import, a log call, a model's `on_delete=` argument or a line
that never runs can be cited for a criterion it has nothing to do with.

This module re-reads each cited line on its own, with its own tokenisation and vocabulary (it does not reuse
the linker's stems or synonym table), and labels it:

  relevant    the line carries a required literal, the criterion's operation, a rejection path for a negative
              criterion, or two or more of the criterion's words;
  weak        live code sharing one criterion word, or a signature line naming the operation;
  irrelevant  boilerplate (imports, braces, logging, bare returns), dead code, outside the linked code, or no
              shared word at all.

A criterion's implementation evidence is *relevant* only when its cited lines, taken together, show both what
is done (operation, literal or rejection path) and to what (a subject word or literal). verdict.py requires that
for SATISFIED. This is a deterministic second reading, not a human judgement of relevance: its agreement with
human reviewers must be measured on the blind holdout (ADR-0008).
"""
from __future__ import annotations

import re

from app.verification.v3.changes import Workspace
from app.verification.v3.lang import is_comment_line, mask_strings, strip_comment
from app.verification.v3.model import Citation, Obligation, Symbol

_WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")
_STOP = frozenset(["a", "an", "the", "and", "or", "for", "to", "of", "in", "on", "with", "by", "as", "be", "is", "are", "was", "were", "that", "this", "it", "its", "from", "at", "can", "must", "should", "could", "will", "would", "may", "via", "into", "their", "our", "your", "all", "any", "each", "every", "only", "not", "no", "if", "else", "then", "than", "when", "while", "has", "have", "had", "been", "being", "do", "does", "done", "they", "them", "there", "here", "also", "so", "such", "which", "who", "whom", "whose", "what", "where", "how", "per", "up", "out", "able", "allowed", "user", "users", "customer", "customers", "system", "app", "application", "feature", "page", "screen", "data", "value", "values"])
# Operation vocabulary, grouped by meaning. Kept here (not shared with linking.py) so the two readings stay separate.
# Verbs only: a noun that names a thing (order, page, invoice, coupon) is a subject, not an operation.
_OPERATIONS: list[set[str]] = [
    {"remove", "delete", "destroy", "unlink", "purge", "drop", "erase", "discard"},
    {"add", "create", "insert", "save", "store", "persist", "upsert", "record", "write", "commit"},
    {"update", "edit", "change", "modify", "patch"},
    {"send", "mail", "email", "notify", "deliver", "publish", "emit"},
    {"hash", "bcrypt", "argon", "argon2", "pbkdf", "scrypt", "digest"},
    {"encrypt", "cipher", "seal", "kms", "fernet"},
    {"lock", "lockout", "locked", "throttle", "ban"},
    {"export", "download", "serialize", "dump"},
    {"import", "upload", "parse", "ingest"},
    {"sort", "orderby", "desc", "asc", "rank"},
    {"filter", "exclude", "hide"},
    {"paginate", "pagination"},
    {"redirect"},
    {"expire", "expires", "expiry", "expired", "ttl"},
    {"retry", "retries", "backoff"},
    {"schedule", "cron"},
    {"quote", "quoted", "quoting", "escape", "escaped"},
    {"refund"},
    {"audit", "log", "track"},
    {"verify", "validate", "confirm"},
    {"cancel", "revoke", "invalidate", "disable"},
    {"apply"},
]
_OPERATION_WORDS = set().union(*_OPERATIONS)
_REJECTION = re.compile(r"\braise\b|\bthrow\b|\babort\s*\(|\bdeny\w*|\bforbid\w*|\breject\w*|\b4\d\d\b|"
                        r"\breturn\s+(?:False|false)\b|\bHTTPException\b|\bValidationError\b|\berrors?\b|\bfail\w*")
_BOILERPLATE = re.compile(r"^\s*(?:import\s|from\s+\S+\s+import\b|use\s+[\w\\]+;|require\s*\(|const\s+\w+\s*=\s*require\(|"
                          r"package\s|namespace\s|[{}()\[\];,]+\s*$|pass\s*$|return\s*;?\s*$|"
                          r"return\s+(?:None|null|nil|undefined)\s*;?\s*$|@\w+\s*$|"
                          r"(?:console|logger|logging|log|Log)\.\w+\(|print\s*\(|echo\s)")
_SIGNATURE = re.compile(r"^\s*(?:export\s+)?(?:public\s+|private\s+|protected\s+|static\s+|async\s+)*"
                        r"(?:def|function|func|fn|class)\s+\w+|^\s*(?:export\s+)?const\s+\w+\s*=\s*(?:async\s*)?\(")


def _norm(w: str) -> str:
    w = w.lower()
    for suf in ("ings", "ing", "ies", "ied", "es", "ed", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf in ("ies", "ied") else "")
    return w


def _criterion_words(text: str) -> set[str]:
    return {_norm(w) for w in re.findall(r"[A-Za-z]+", text) if len(w) >= 3 and w.lower() not in _STOP}


def _line_words(line: str, language: str | None) -> set[str]:
    code = strip_comment(line, language)
    short = " ".join(v for v in re.findall(r"['\"`]([^'\"`]{1,40})['\"`]", code) if len(v.split()) <= 3)
    return {_norm(w) for w in _WORD.findall(mask_strings(code) + " " + short) if len(w) >= 2}


def _same(a: str, b: str) -> bool:
    if a == b:
        return True
    return len(a) >= 4 and len(b) >= 4 and (a.startswith(b[:5]) or b.startswith(a[:5]))


def _operation_hit(crit: set[str], code: set[str]) -> bool:
    for group in _OPERATIONS:
        g = {_norm(x) for x in group}
        if any(_same(c, x) for c in crit for x in g) and any(_same(t, x) for t in code for x in g):
            return True
    return False


def _literal_hit(literals: list[str], line: str) -> bool:
    low = line.lower()
    for lit in literals:
        lit_l = lit.lower()
        if lit_l in low:
            return True
        m = re.match(r"^(?:get|post|put|patch|delete)\s+(/\S+)$", lit_l)
        if m and all(seg in low for seg in m.group(1).split("/") if seg and not seg.startswith((":", "{", "<"))):
            return True
        num = re.match(r"^(\d+(?:\.\d+)?)", lit_l)
        if num and re.search(rf"(?<![\w.]){re.escape(num.group(1))}(?![\w.])", low):
            return True
    return False


def label(ob: Obligation, c: Citation, ws: Workspace, linked: list[Symbol], dead: dict[str, set[int]]) -> None:
    fv = ws.files.get(c.path)
    if fv is None or c.line_start < 1 or c.line_start > len(fv.lines):
        c.relevance, c.relevance_reason = "irrelevant", "cited line is not in the post-change file"
        return
    line = fv.line(c.line_start)
    if c.role == "test":
        _label_test(ob, c, ws)
        return
    if c.role == "reachability":
        c.relevance, c.relevance_reason = None, "wiring evidence (reachability path), not judged for relevance"
        return
    if not line.strip() or is_comment_line(line):
        c.relevance, c.relevance_reason = "irrelevant", "comment or blank line"
        return
    if c.line_start in dead.get(c.path, set()):
        c.relevance, c.relevance_reason = "irrelevant", "line never runs (after an unconditional return/raise)"
        return
    if not any(s.path == c.path and s.start <= c.line_start <= s.end for s in linked):
        c.relevance, c.relevance_reason = "irrelevant", "line is outside the code linked to this criterion"
        return
    if _BOILERPLATE.search(strip_comment(line, fv.language)):
        c.relevance, c.relevance_reason = "irrelevant", "boilerplate line (import, brace, logging or bare return)"
        return
    crit = _criterion_words(ob.text)
    code = _line_words(line, fv.language)
    shared = {w for w in crit if any(_same(w, t) for t in code)}
    op = _operation_hit(crit, code)
    lit = _literal_hit(ob.literals, line)
    rej = ob.kind == "negative" and bool(_REJECTION.search(strip_comment(line, fv.language)))
    if _SIGNATURE.search(line):
        c.relevance = "weak" if (op or shared) else "irrelevant"
        c.relevance_reason = "signature line: names the code, does not show what it does"
    elif lit or op or rej or len(shared) >= 2:
        c.relevance = "relevant"
        c.relevance_reason = ", ".join(x for x, ok in (("required value", lit), ("operation", op),
                                                       ("rejection path", rej), (f"terms {sorted(shared)}",
                                                                                  len(shared) >= 2)) if ok)
    elif shared:
        c.relevance, c.relevance_reason = "weak", f"shares one criterion term {sorted(shared)}"
    else:
        c.relevance, c.relevance_reason = "irrelevant", "shares no term, value or operation with the criterion"


def _label_test(ob: Obligation, c: Citation, ws: Workspace) -> None:
    fv = ws.files[c.path]
    body = fv.lines[c.line_start - 1:c.line_start + 40]
    asserts = [ln for ln in body if re.search(r"assert|expect\(|should|->assert|t\.(?:Error|Fatal)", ln)]
    crit = _criterion_words(ob.text)
    words = set().union(*(_line_words(ln, fv.language) for ln in asserts)) if asserts else set()
    words |= {_norm(w) for w in _WORD.findall(fv.line(c.line_start)) if len(w) >= 2}   # name, incl. quoted titles
    shared = {w for w in crit if any(_same(w, t) for t in words)}
    if any(_literal_hit(ob.literals, ln) for ln in asserts) or len(shared) >= 2 or _operation_hit(crit, words):
        c.relevance, c.relevance_reason = "relevant", "assertions or test name address the criterion"
    elif shared:
        c.relevance, c.relevance_reason = "weak", f"test shares one criterion term {sorted(shared)}"
    else:
        c.relevance, c.relevance_reason = "irrelevant", "test does not assert anything the criterion names"


def assess_set(ob: Obligation, citations: list[Citation], ws: Workspace, executed: bool = False) -> str:
    """Relevance of a criterion's implementation evidence as a whole.

    relevant  some cited line is body code (not only a signature) and the cited lines together cover the
              criterion: when it names an operation, a required value or a rejection, that is present and so is
              at least one of its subjects; when it states a relation ("X equals Y"), at least half its words.
    weak      something related was cited, but not enough to show the criterion being implemented.

    The operation, value or rejection must always be in code. When `executed` (a relevant test ran and passed
    against this revision), *who or what it applies to* may be established by that test instead: e.g. a policy
    that denies every non-admin never names "editors", while the passing test logs in as an editor.
    """
    impl = [c for c in citations if c.role == "implementation" and c.valid and c.relevance in ("relevant", "weak")]
    if not impl:
        return "irrelevant"
    body = [c for c in impl if not _SIGNATURE.search(ws.files[c.path].line(c.line_start))]
    if not body:
        return "weak"
    crit = _criterion_words(ob.text)
    op_norm = {_norm(x) for x in _OPERATION_WORDS}
    ops = {w for w in crit if any(_same(w, x) for x in op_norm)}
    subjects = crit - ops
    union: set[str] = set()
    what = False
    for c in impl:
        fv = ws.files[c.path]
        ln = fv.line(c.line_start)
        code = _line_words(ln, fv.language)
        union |= code
        if _literal_hit(ob.literals, ln) or (ob.kind == "negative" and _REJECTION.search(strip_comment(ln, fv.language))):
            what = True
    what = what or _operation_hit(crit, union)
    covered = {w for w in crit if any(_same(w, t) for t in union)}
    if executed:
        for c in citations:
            if c.role == "test" and c.relevance == "relevant" and c.path in ws.files:
                fv = ws.files[c.path]
                tw = {_norm(w) for ln in fv.lines[c.line_start - 1:c.line_start + 40] for w in _WORD.findall(ln)}
                covered |= {w for w in subjects if any(_same(w, t) for t in tw)}
    if ops or ob.literals or ob.kind == "negative":
        ok = what and (not subjects or bool(covered & subjects))
    else:
        ok = len(covered) >= min(2, len(crit)) and len(covered) * 2 >= len(crit)
    return "relevant" if ok else "weak"
