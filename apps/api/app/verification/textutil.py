"""Tokenisation shared by the analysis modules."""
from __future__ import annotations

import re

STOP = frozenset(["a", "an", "the", "and", "or", "for", "to", "of", "in", "on", "with", "by", "as", "be", "is", "are", "was", "were", "that", "this", "it", "from", "at", "can", "must", "should", "could", "will", "via", "into", "their", "our", "your", "all", "any", "new", "add", "build", "create", "implement", "support", "allow", "enable", "feature", "system", "user", "users", "app", "application", "page", "endpoint", "when", "then", "than", "also", "each", "every", "only", "not", "no", "if", "else", "has", "have", "having", "been", "being", "do", "does", "done", "they", "them", "its", "his", "her", "out", "up", "per"])
# Words describing an outcome; they're checked through code constructs (raise/throw/error return), not as identifiers.
OUTCOME_CUES = {
    "reject": "error", "deny": "error", "refus": "error", "block": "error", "forbid": "error", "disallow": "error",
    "prevent": "error", "fail": "error", "invalid": "error", "error": "error", "expir": "error", "unauthoriz": "error",
    "forbidden": "error", "403": "error", "401": "error", "422": "error", "400": "error",
}
GENERIC = frozenset({"error", "code", "result", "value", "data", "item", "thing", "record", "records", "status", "response"})

_camel = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def stem(w: str) -> str:
    w = w.lower()
    for suf in ("ations", "ation", "ingly", "ing", "edly", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def split_identifiers(text: str) -> list[str]:
    out: list[str] = []
    for raw in re.findall(r"[A-Za-z][A-Za-z0-9]*|\d+", text):
        for part in _camel.sub(" ", raw).split():
            out.append(part.lower())
    return out


def stems(text: str, *, drop_stop: bool = True) -> set[str]:
    res = set()
    for w in split_identifiers(text):
        if len(w) < 3 or w.isdigit():
            continue
        if drop_stop and w in STOP:
            continue
        res.add(stem(w))
    return res


_COMMENT = re.compile(r"^\s*(?:#|//|--|/\*|\*|<!--)")


def is_comment(line: str) -> bool:
    return bool(_COMMENT.match(line))


def strip_inline_comment(line: str) -> str:
    # Good enough for anchors: cut a trailing "  # ..." or " // ..." that is not inside quotes.
    out, quote = [], ""
    i = 0
    while i < len(line):
        ch = line[i]
        if quote:
            out.append(ch)
            if ch == quote and line[i - 1] != "\\":
                quote = ""
        elif ch in "\"'`":
            quote = ch
            out.append(ch)
        elif ch == "#" or (ch == "/" and line[i:i + 2] == "//"):
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out)
