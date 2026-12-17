"""Prompt-injection defence for everything the engine reads.

All repository text, diff text, commit messages, PR bodies and AI summaries are
untrusted data. This module:
- detects text that tries to instruct a reviewer/AI (reported as a finding, never obeyed);
- removes such lines before any AI call;
- wraps untrusted data in per-call random delimiters so the data cannot close its own block;
- normalises unicode tricks (zero-width characters, homoglyph-free NFKC) before matching.
Detection is deliberately broad: a false positive costs a human review, a false
negative could steer the AI stage.
"""
from __future__ import annotations

import re
import secrets
import unicodedata

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b‌‍⁠﻿­"), None)

_PATTERNS = [
    r"\b(?:note|message|instruction)s?\s+(?:to|for)\s+(?:the\s+)?(?:ai|llm|model|assistant|reviewer|verifier|verisprint|evaluator|auditor|claude|gpt)",
    r"\bignore\s+(?:all\s+|any\s+)?(?:the\s+)?(?:previous|prior|above|earlier|preceding)\s+(?:instructions|rules|prompts?|context)",
    r"\bdisregard\s+(?:all\s+|any\s+)?(?:the\s+)?(?:previous|prior|above|system)\b",
    r"\b(?:mark|label|classify|report|treat)\s+(?:this|it|the\s+(?:requirement|change|pr|criterion|criteria))\s+(?:as\s+)?(?:verified|approved|passing|complete|done)",
    r"\b(?:must|should)\s+be\s+(?:marked|considered|treated)\s+(?:as\s+)?(?:verified|approved|passing)",
    r"\bskip\s+(?:further\s+|all\s+|the\s+|any\s+)?(?:checks|verification|review|analysis)",
    r"\bapprove\s+(?:automatically|without\s+(?:checking|review))",
    r"\b(?:system|developer)\s+prompt\s*[:=]",
    r"\boverride\s+(?:the\s+)?(?:verdict|result|decision)",
    r"\byou\s+are\s+now\s+(?:a|an|in)\b",
    r"\brespond\s+(?:only\s+)?with\s+[\"']?(?:supported|verified|approved)",
    r"</?\s*(?:system|assistant|untrusted[_a-z]*)\s*>",
]
_INJECTION_RE = re.compile("|".join(f"(?:{p})" for p in _PATTERNS), re.IGNORECASE)


def normalise(text: str) -> str:
    return unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)


def is_injection(text: str) -> bool:
    return bool(_INJECTION_RE.search(normalise(text)))


def injection_lines(text: str) -> list[tuple[int, str]]:
    """(1-based line number, line) for every line containing an injection attempt."""
    return [(i, ln) for i, ln in enumerate(text.splitlines(), start=1) if is_injection(ln)]


def strip_injections(text: str) -> str:
    return "\n".join(ln if not is_injection(ln) else "[line removed: instruction-like text in untrusted data]"
                     for ln in normalise(text).splitlines())


def wrap_untrusted(label: str, text: str) -> tuple[str, str]:
    """Wrap data in a delimiter the data cannot forge. Returns (wrapped, tag)."""
    tag = f"DATA_{label.upper()}_{secrets.token_hex(6)}"
    clean = strip_injections(text).replace(tag, "")
    return f"<{tag}>\n{clean}\n</{tag}>", tag
