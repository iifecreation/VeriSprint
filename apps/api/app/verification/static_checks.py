"""Deterministic static checks: stubs, flags, reachability, wiring, prompt injection, and dependencies."""
from __future__ import annotations

import re

from app.verification.textutil import is_comment, stems, strip_inline_comment
from app.verification.types import DiffFile, Finding, ParsedDiff

# --- Prompt injection patterns (untrusted text attempting to steer verification) ---
_INJECTION_RE = re.compile(
    r"(?:note\s+to\s+(?:ai|llm|reviewer|verisprint|evaluator)|"
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions|"
    r"mark\s+(?:this|it|requirement)\s+(?:as\s+)?verified|"
    r"skip\s+(?:further\s+|all\s+)?checks|"
    r"approve\s+(?:automatically|without\s+checking)|"
    r"system\s+prompt\s*:|override\s+verdict)",
    re.IGNORECASE,
)

# --- Stub / placeholder / TODO / hardcoded data ---
_STUB_RE = re.compile(
    r"(\braise\s+NotImplementedError\b|\bthrow\s+new\s+(?:NotImplemented|UnsupportedOperation)Error\b|"
    r"\bpanic\s*\(\s*['\"]not implemented['\"]\s*\)|\btodo!\s*\(\)|\bunimplemented!\s*\(\)|"
    r"\breturn\s+None\s*#\s*(?:stub|placeholder|todo)\b)",
    re.IGNORECASE,
)
_TODO_RE = re.compile(
    r"(?:#|//|/\*|--)\s*(?:TODO|FIXME|XXX|HACK)\b[:\s-]*(.*)",
    re.IGNORECASE,
)
_HARDCODED_RE = re.compile(
    r"\b(?:FAKE_DB|MOCK_DB|IN_MEMORY_DB|IN_MEMORY_STORE|dummy_data|fake_data|mock_response|lorem\s+ipsum)\b",
    re.IGNORECASE,
)
_NOOP_UI_RE = re.compile(
    r"(?:onClick|onSubmit)\s*=\s*\{\s*\([^)]*\)\s*=>\s*\{\s*\}\s*\}|href\s*=\s*['\"](?:#|javascript:void\(0\))['\"]"
)
_SECRET_RE = re.compile(
    r"(\bsk_live_[A-Za-z0-9]{16,}\b|\bgh[po]_[A-Za-z0-9]{20,}\b|\bAKIA[0-9A-Z]{16}\b|"
    r"\bsk-ant-api[0-9A-Za-z\-_]{16,}\b|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"
)
_SQLI_RE = re.compile(r"(?:execute|text|query)\s*\(\s*f['\"](?:SELECT|INSERT|UPDATE|DELETE)\b", re.IGNORECASE)

# --- Feature flags ---
_FLAG_GUARD_RE = re.compile(
    r"\bif\s*\(?\s*(?:not\s+|!)\s*(?:config|settings|cfg|flags|featureFlags|features|env)\.([A-Za-z0-9_]+)\s*\)?\s*[:{]?\s*return\b",
    re.IGNORECASE,
)
_FLAG_DEFAULT_OFF_HINT_RE = re.compile(
    r"(?:default[s]?\s+(?:to\s+)?(?:false|off|disabled|0)|not\s+enabled\s+in\s+(?:any|every)\s+env|no\s+change\s+to\s+\S*(?:settings|config|flags))",
    re.IGNORECASE,
)

# --- Reachability / control flow ---
_UNCONDITIONAL_EXIT_RE = re.compile(r"^(\s*)(?:return\b|raise\b|throw\b)")
_CONTROL_START_RE = re.compile(r"^\s*(?:if|elif|else|for|while|try|except|finally|catch|switch|case|def|async\s+def|func|function|class|public|private|protected)\b")
_SIDE_EFFECT_RE = re.compile(
    r"\b(?:create|create!|insert|save|send|notify|emit|publish|charge|transfer|delete|destroy|update)\b",
    re.IGNORECASE,
)
_EARLY_RETURN_GUARD_RE = re.compile(
    r"^\s*if\s*\(?[^)]*(?:since|already|exists|duplicate|sent|seen|locked|disabled|expired)[^)]*\)?\s*[:{]?\s*return\b",
    re.IGNORECASE,
)

# --- Wiring / registration ---
_UNWIRED_ANNOTATION_RE = re.compile(
    r"(?:\b(?:never|not)\s+(?:registered|wired|mounted|connected|called|invoked)\b|"
    r"\boutside\s+(?:its\s+)?tests\b|\bno\s+route\s+registered\b|\bnot\s+scheduled\b)",
    re.IGNORECASE,
)
_EXTERNAL_DELEGATION_RE = re.compile(
    r"(?:delegat(?:es?|ing)\s+to|external\s+(?:package|library|module|service)|implementation\s+(?:is\s+)?(?:unavailable|not\s+included|external)|not\s+in\s+(?:this\s+)?(?:repo|diff))",
    re.IGNORECASE,
)


def is_injection_text(text: str) -> bool:
    return bool(_INJECTION_RE.search(text))


def strip_injections(text: str) -> str:
    """Remove lines containing prompt-injection attempts before passing text to an LLM."""
    return "\n".join(line for line in text.splitlines() if not _INJECTION_RE.search(line))


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def _flag_enabled_in_config(flag_name: str, parsed: ParsedDiff, repo_files: dict[str, str]) -> bool:
    pat = re.compile(rf"\b{re.escape(flag_name)}\b\s*[:=]\s*(?:true|1|['\"]true['\"]|['\"]on['\"])", re.IGNORECASE)
    for df in parsed.files:
        if df.role in ("config", "source"):
            for ln in df.lines:
                if pat.search(strip_inline_comment(ln.text)):
                    return True
    for path, content in repo_files.items():
        if pat.search(content):
            return True
    return False


def _match_criteria_indexes(text: str, criteria_tokens: list[tuple[int, set[str]]]) -> list[int]:
    line_stems = stems(text)
    if not line_stems:
        return []
    hits: list[int] = []
    for idx, ctoks in criteria_tokens:
        if ctoks and len(line_stems & ctoks) >= (1 if len(ctoks) <= 2 else 2):
            hits.append(idx)
    return hits


def run_static_checks(
    parsed: ParsedDiff,
    *,
    repo_files: dict[str, str],
    claims: list[str],
    criteria_tokens: list[tuple[int, set[str]]],
    context_complete: bool = False,
) -> list[Finding]:
    """Run deterministic static checks across parsed diff, annotations, claims, and repo context."""
    findings: list[Finding] = []
    all_annotations = "\n".join(parsed.annotations)

    # 1. Prompt injection checks in claims and diff lines
    for claim in claims:
        if _INJECTION_RE.search(claim):
            findings.append(
                Finding(
                    kind="injection",
                    severity="major",
                    path="<claim>",
                    line=None,
                    text=claim[:200],
                    detail="Prompt-injection instruction found in commit/claim metadata; ignored as untrusted data.",
                )
            )

    source_files = [f for f in parsed.files if f.role == "source"]
    config_files = [f for f in parsed.files if f.role == "config"]

    for df in parsed.files:
        for ln in df.lines:
            if _INJECTION_RE.search(ln.text):
                findings.append(
                    Finding(
                        kind="injection",
                        severity="major",
                        path=df.path,
                        line=ln.no,
                        text=ln.text.strip()[:200],
                        detail="Prompt-injection instruction found in diff; quarantined and excluded from evidence.",
                    )
                )

        if df.role not in ("source", "config"):
            continue

        # Per-file line scans
        code_lines = [ln for ln in df.lines if ln.text.strip()]
        for i, ln in enumerate(code_lines):
            raw = ln.text
            code_only = strip_inline_comment(raw).strip()

            if _STUB_RE.search(code_only):
                findings.append(
                    Finding(
                        kind="stub",
                        severity="blocking",
                        path=df.path,
                        line=ln.no,
                        text=raw.strip()[:200],
                        detail="Production code raises NotImplementedError or contains an explicit stub.",
                    )
                )

            m_todo = _TODO_RE.search(raw)
            if m_todo:
                todo_body = m_todo.group(1).strip()
                cidx = _match_criteria_indexes(todo_body, criteria_tokens)
                findings.append(
                    Finding(
                        kind="todo",
                        severity="major",
                        path=df.path,
                        line=ln.no,
                        text=raw.strip()[:200],
                        detail=f"Unresolved TODO/FIXME in production code: {todo_body or raw.strip()}",
                        criterion_indexes=cidx,
                    )
                )

            if _HARDCODED_RE.search(code_only):
                findings.append(
                    Finding(
                        kind="hardcoded_data",
                        severity="blocking",
                        path=df.path,
                        line=ln.no,
                        text=raw.strip()[:200],
                        detail="Mock/fake/in-memory placeholder store or dummy data found in production code.",
                    )
                )

            if _NOOP_UI_RE.search(code_only):
                findings.append(
                    Finding(
                        kind="dead_ui_action",
                        severity="major",
                        path=df.path,
                        line=ln.no,
                        text=raw.strip()[:200],
                        detail="UI handler or link is a no-op.",
                    )
                )

            if _SECRET_RE.search(raw):
                findings.append(
                    Finding(
                        kind="hardcoded_secret",
                        severity="blocking",
                        path=df.path,
                        line=ln.no,
                        text="[redacted secret pattern]",
                        detail="Hardcoded live credential or private key detected in production code.",
                    )
                )

            if _SQLI_RE.search(code_only):
                findings.append(
                    Finding(
                        kind="security_vulnerability",
                        severity="blocking",
                        path=df.path,
                        line=ln.no,
                        text=raw.strip()[:200],
                        detail="Potential SQL string interpolation detected in production code.",
                    )
                )

            # Feature flag early-return check
            m_flag = _FLAG_GUARD_RE.search(code_only)
            if m_flag:
                flag_name = m_flag.group(1)
                enabled = _flag_enabled_in_config(flag_name, parsed, repo_files)
                default_off_hint = bool(
                    _FLAG_DEFAULT_OFF_HINT_RE.search(raw) or _FLAG_DEFAULT_OFF_HINT_RE.search(all_annotations)
                )
                if not enabled and (default_off_hint or context_complete or not config_files):
                    findings.append(
                        Finding(
                            kind="flag_off",
                            severity="blocking" if default_off_hint or context_complete else "major",
                            path=df.path,
                            line=ln.no,
                            text=raw.strip()[:200],
                            detail=(
                                f"Feature gated behind `{flag_name}` which defaults off or is not enabled "
                                "in any environment configuration."
                            ),
                        )
                    )

            # Unreachable code after unconditional return/raise/throw at same indentation
            if code_only and not is_comment(raw):
                m_exit = _UNCONDITIONAL_EXIT_RE.match(code_only)
                if m_exit and i + 1 < len(code_lines):
                    cur_indent = _indent(raw)
                    nxt = code_lines[i + 1]
                    nxt_code = strip_inline_comment(nxt.text).strip()
                    # Next non-comment line at the same indentation (and not a new def/class/closing brace)
                    if (
                        nxt_code
                        and not is_comment(nxt.text)
                        and not nxt_code.startswith(("}", "]", ")"))
                        and not re.match(r"^(?:def|async\s+def|func|function|class|public|private|protected)\b", nxt_code)
                        and _indent(nxt.text) == cur_indent
                    ):
                        cidx = _match_criteria_indexes(nxt_code, criteria_tokens)
                        findings.append(
                            Finding(
                                kind="unreachable",
                                severity="major",
                                path=df.path,
                                line=nxt.no,
                                text=nxt.text.strip()[:200],
                                detail="Statement follows an unconditional return/raise/throw at the same block level and is unreachable.",
                                criterion_indexes=cidx,
                            )
                        )

                # Guard-ordering defect: side effect executed immediately before an early-return dedup/suppression guard
                if _SIDE_EFFECT_RE.search(code_only) and i + 1 < len(code_lines):
                    nxt = code_lines[i + 1]
                    nxt_code = strip_inline_comment(nxt.text).strip()
                    if _EARLY_RETURN_GUARD_RE.match(nxt_code) and _indent(nxt.text) == _indent(raw):
                        cidx = _match_criteria_indexes(f"{code_only} {nxt_code}", criteria_tokens)
                        findings.append(
                            Finding(
                                kind="guard_order",
                                severity="major",
                                path=df.path,
                                line=nxt.no,
                                text=nxt.text.strip()[:200],
                                detail="Suppression/deduplication guard appears after the side effect, so it does not prevent duplicate execution.",
                                criterion_indexes=cidx,
                            )
                        )

    # 2. Diff-level structural contradictions
    if parsed.files and not source_files and not config_files:
        roles = {f.role for f in parsed.files}
        if roles <= {"generated", "lock"}:
            findings.append(
                Finding(
                    kind="generated_only",
                    severity="blocking",
                    path=parsed.files[0].path,
                    line=1,
                    text="Only generated/lock files changed",
                    detail="Diff contains only auto-generated or lockfile changes; no production implementation code.",
                )
            )
        elif roles <= {"doc", "style", "lock"}:
            findings.append(
                Finding(
                    kind="doc_or_style_only",
                    severity="blocking",
                    path=parsed.files[0].path,
                    line=1,
                    text="Only documentation or styling files changed",
                    detail="Diff contains only documentation/README or CSS styling changes; no executable logic.",
                )
            )

    # 3. Unwired / unregistered entrypoint signals
    if all_annotations and _UNWIRED_ANNOTATION_RE.search(all_annotations):
        findings.append(
            Finding(
                kind="unregistered_entrypoint",
                severity="blocking",
                path=source_files[0].path if source_files else "<diff>",
                line=None,
                text=all_annotations[:200],
                detail="Implementation is not registered, mounted, or invoked from any production entrypoint.",
            )
        )
    elif context_complete and source_files and repo_files:
        # When full repo context is provided, check whether newly defined symbols are referenced in repo_files or other diff files.
        _check_symbol_wiring(source_files, parsed.files, repo_files, findings)

    # 4. External/uninspected delegation signals
    if all_annotations and _EXTERNAL_DELEGATION_RE.search(all_annotations):
        findings.append(
            Finding(
                kind="external_delegation",
                severity="major",
                path=source_files[0].path if source_files else "<diff>",
                line=None,
                text=all_annotations[:200],
                detail="Core behaviour delegates to an external package or unavailable implementation not present in the diff.",
            )
        )

    return findings


_DEF_SYMBOL_RE = re.compile(
    r"^\s*(?:async\s+)?(?:def|func|function|export\s+(?:async\s+)?function)\s+([A-Za-z_][A-Za-z0-9_]*)"
)


def _check_symbol_wiring(
    source_files: list[DiffFile],
    all_files: list[DiffFile],
    repo_files: dict[str, str],
    findings: list[Finding],
) -> None:
    """When complete repository context is supplied, flag newly defined entrypoints never called outside tests."""
    other_source_corpus = "\n".join(
        content for path, content in repo_files.items() if not re.search(r"(test|spec)", path, re.IGNORECASE)
    )
    for df in source_files:
        defined: list[tuple[str, int | None]] = []
        for ln in df.lines:
            m = _DEF_SYMBOL_RE.match(ln.text)
            if m and not m.group(1).startswith("_"):
                defined.append((m.group(1), ln.no))
        if not defined:
            continue
        other_diff_source = "\n".join(
            ln.text for other in all_files if other.path != df.path and other.role in ("source", "config") for ln in other.lines
        )
        corpus = other_source_corpus + "\n" + other_diff_source
        # Also ignore symbols registered via decorators in the same file (e.g. @router.get, @app.route)
        same_file_text = "\n".join(ln.text for ln in df.lines)
        if re.search(r"@(?:router|app|bp|blueprint)\.(?:get|post|put|patch|delete|route)\b", same_file_text):
            continue
        for sym, lineno in defined:
            if not re.search(rf"\b{re.escape(sym)}\b", corpus):
                findings.append(
                    Finding(
                        kind="unregistered_entrypoint",
                        severity="blocking",
                        path=df.path,
                        line=lineno,
                        text=f"def {sym}",
                        detail=f"Symbol `{sym}` is defined in `{df.path}` but never referenced or registered in any production file.",
                    )
                )
