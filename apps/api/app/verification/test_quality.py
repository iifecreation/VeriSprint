"""Test quality and meaningful assertion analysis."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.verification.textutil import is_comment, stems, strip_inline_comment
from app.verification.types import Criterion, DiffFile, Finding, ParsedDiff

_TEST_HEADER_RE = re.compile(
    r"^\s*(?:(?:#|//)\s*test\s*:\s*(.+)|"
    r"(?:async\s+)?def\s+(test_[A-Za-z0-9_]+)\s*\(|"
    r"(?:it|test)\s*\(\s*['\"]([^'\"]+)['\"]|"
    r"func\s+(Test[A-Za-z0-9_]+)\s*\(|"
    r"public\s+function\s+(test[A-Za-z0-9_]+)\s*\()",
    re.IGNORECASE,
)

_TAUTOLOGY_RE = re.compile(
    r"(\bassert\s+True\b|\bassert\s+1\s*==\s*1\b|\bexpect\s*\(\s*true\s*\)\.toBe\s*\(\s*true\s*\)|"
    r"\bassertTrue\s*\(\s*true\s*\)|\bassertEqual\s*\(\s*1\s*,\s*1\s*\))",
    re.IGNORECASE,
)

_MOCK_SUBJECT_RE = re.compile(
    r"\bmock\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)\.(?:returns?|return_value|mockReturnValue|resolves)\b",
    re.IGNORECASE,
)

_ASSERTION_RE = re.compile(
    r"(\bassert\w*\b|\bexpect\s*\(|\bshould\b|\bpytest\.raises\b|\bassertRaises\b|\bt\.(?:Error|Fatal|Fail)\w*\b|\btoThrow\b|\brejects\b)",
    re.IGNORECASE,
)

_FLAG_FORCE_RE = re.compile(
    r"(?:config|settings|cfg|flags|featureFlags)\.([A-Za-z0-9_]+)\s*=\s*(?:true|True|1)\b"
)


@dataclass
class TestBlock:
    path: str
    line_start: int | None
    line_end: int | None
    name: str
    lines: list[str] = field(default_factory=list)
    quality: str = "meaningful"  # meaningful | tautological | mocked_subject | no_assertion
    reason: str = ""


def _extract_test_blocks(df: DiffFile) -> list[TestBlock]:
    blocks: list[TestBlock] = []
    current: TestBlock | None = None
    for ln in df.lines:
        m = _TEST_HEADER_RE.match(ln.text)
        if m:
            name = next((g for g in m.groups() if g), ln.text.strip())
            current = TestBlock(path=df.path, line_start=ln.no, line_end=ln.no, name=name.strip(), lines=[ln.text])
            blocks.append(current)
        elif current is not None:
            current.lines.append(ln.text)
            current.line_end = ln.no
        else:
            # Top-level test lines before any explicit header
            if ln.text.strip():
                current = TestBlock(path=df.path, line_start=ln.no, line_end=ln.no, name=df.path, lines=[ln.text])
                blocks.append(current)
    return blocks


def _evaluate_block(block: TestBlock) -> None:
    body_lines = block.lines[1:] if len(block.lines) > 1 else block.lines
    code_lines = [strip_inline_comment(l).strip() for l in body_lines if l.strip() and not is_comment(l)]
    body = "\n".join(code_lines)

    if not body:
        block.quality = "no_assertion"
        block.reason = "Test block contains no executable statements or assertions."
        return

    # 1. Mocked subject: mocks function X and asserts X(...) returns the mocked value
    m_mock = _MOCK_SUBJECT_RE.search(body)
    if m_mock:
        sym = m_mock.group(1)
        if re.search(rf"\b(?:assert|expect)\b.*\b{re.escape(sym)}\s*\(", body):
            block.quality = "mocked_subject"
            block.reason = f"Test mocks `{sym}` and asserts the mocked return value instead of testing real behaviour."
            return

    # 2. Tautological assertion (and no other real assertion)
    if _TAUTOLOGY_RE.search(body):
        non_taut_lines = [l for l in code_lines if not _TAUTOLOGY_RE.search(l)]
        if not any(_ASSERTION_RE.search(l) for l in non_taut_lines):
            block.quality = "tautological"
            block.reason = "Test only executes a tautological assertion (e.g. `assert True`)."
            return

    # 3. Missing assertion
    if not _ASSERTION_RE.search(body):
        block.quality = "no_assertion"
        block.reason = "Test block has no assertion verifying behaviour."
        return

    block.quality = "meaningful"


def analyze_tests(
    parsed: ParsedDiff,
    criteria: list[Criterion],
) -> tuple[dict[int, tuple[str, list[TestBlock]]], list[Finding]]:
    """Analyze test files in the diff, emit test-quality findings, and map test quality per criterion.

    Returns:
        per_criterion: dict[criterion.index, (status, matched_blocks)]
            status is one of: meaningful | ineffective | none
        findings: list[Finding]
    """
    test_files = [f for f in parsed.files if f.role == "test"]
    all_blocks: list[TestBlock] = []
    findings: list[Finding] = []

    for tf in test_files:
        # Check for tests forcing feature flags on
        for ln in tf.lines:
            m_flag = _FLAG_FORCE_RE.search(ln.text)
            if m_flag:
                findings.append(
                    Finding(
                        kind="flag_forced_in_test",
                        severity="info",
                        path=tf.path,
                        line=ln.no,
                        text=ln.text.strip()[:200],
                        detail=f"Test forces feature flag `{m_flag.group(1)}` on.",
                    )
                )

        blocks = _extract_test_blocks(tf)
        for blk in blocks:
            _evaluate_block(blk)
            all_blocks.append(blk)
            if blk.quality == "tautological":
                findings.append(
                    Finding(
                        kind="tautological_test",
                        severity="major",
                        path=blk.path,
                        line=blk.line_start,
                        text=blk.name[:200],
                        detail=blk.reason,
                    )
                )
            elif blk.quality == "mocked_subject":
                findings.append(
                    Finding(
                        kind="mocked_subject",
                        severity="major",
                        path=blk.path,
                        line=blk.line_start,
                        text=blk.name[:200],
                        detail=blk.reason,
                    )
                )
            elif blk.quality == "no_assertion":
                findings.append(
                    Finding(
                        kind="no_assertion",
                        severity="minor",
                        path=blk.path,
                        line=blk.line_start,
                        text=blk.name[:200],
                        detail=blk.reason,
                    )
                )

    per_criterion: dict[int, tuple[str, list[TestBlock]]] = {}
    for c in criteria:
        ctoks = set(c.tokens)
        need = 1 if len(ctoks) <= 2 else 2
        matched: list[TestBlock] = []
        for blk in all_blocks:
            hay = stems(f"{blk.name} {' '.join(blk.lines)}")
            if ctoks and len(ctoks & hay) >= need:
                matched.append(blk)

        if not matched:
            per_criterion[c.index] = ("none", [])
        elif any(b.quality == "meaningful" for b in matched):
            per_criterion[c.index] = ("meaningful", matched)
        else:
            per_criterion[c.index] = ("ineffective", matched)

    return per_criterion, findings
