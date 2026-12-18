"""Stub, placeholder, hardcoded-data, dead-code and security anti-pattern detection (RC2-6).

Works on changed symbols (whole bodies, so an unchanged `return {"ok": True}`
inside a changed function is still seen) and on changed lines. Python bodies
are inspected structurally with `ast`; other languages with body-level rules.
"""
from __future__ import annotations

import ast
import re

from app.verification.v3.changes import Workspace
from app.verification.v3.lang import is_comment_line, strip_comment
from app.verification.v3.model import Finding, Symbol
from app.verification.v3.symbols import CodeIndex

_TODO = re.compile(r"(?:#|//|/\*|\*|--)\s*(?:TODO|FIXME|XXX|HACK|STUB)\b[:\s-]*(.*)", re.IGNORECASE)
_NOT_IMPL = re.compile(r"\braise\s+NotImplementedError\b|\bthrow\s+new\s+(?:\w+\.)?(?:NotImplemented\w*|"
                       r"UnsupportedOperation\w*)\b|\bthrow\s+new\s+Error\s*\(\s*['\"`][^'\"`]*not\s+(?:yet\s+)?"
                       r"implemented|\bpanic\s*\(\s*\"(?:not implemented|TODO|unimplemented)|\btodo!\s*\(|"
                       r"\bunimplemented!\s*\(|\bthrow\s+new\s+\\?(?:Exception|LogicException|RuntimeException)\s*\(\s*['\"]"
                       r"(?:not\s+implemented|todo)", re.IGNORECASE)
_FAKE_DATA = re.compile(r"\b(?:FAKE|MOCK|DUMMY|STUB|SAMPLE|PLACEHOLDER)_[A-Z_]+\b|\b(?:fake|mock|dummy|stub|sample|"
                        r"placeholder)(?:_?[Dd]ata|_?[Rr]esponse|_?[Uu]sers?|_?[Rr]esults?|_?[Ss]tore|_?DB|_?[Dd]b)\b|"
                        r"\blorem\s+ipsum\b|\bfaker\.|\bIN_MEMORY_(?:DB|STORE)\b", re.IGNORECASE)
_SLEEP_ONLY = re.compile(r"^\s*(?:await\s+)?(?:time\.sleep|asyncio\.sleep|sleep|setTimeout|usleep)\s*\(")
_DISABLED = re.compile(r"^\s*(?:if\s*\(?\s*(?:False|false|0)\s*\)?\s*[:{]|if\s+0\s*:)")
_NOOP_UI = re.compile(r"(?:onClick|onSubmit|onChange|onPress)\s*=\s*\{\s*\(\s*\)\s*=>\s*(?:\{\s*\}|null|undefined)\s*\}|"
                      r"href\s*=\s*['\"](?:#|javascript:void\(0\);?)['\"]")
_SECRET = re.compile(r"\bsk_live_[A-Za-z0-9]{16,}\b|\bgh[pousr]_[A-Za-z0-9]{30,}\b|\bAKIA[0-9A-Z]{16}\b|"
                     r"\bsk-ant-[A-Za-z0-9\-_]{20,}\b|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
                     r"\bxox[abp]-[A-Za-z0-9-]{20,}")
_SQLI = re.compile(r"(?:execute|query|raw|text|prepare)\s*\(\s*(?:f['\"]|['\"][^'\"]*['\"]\s*(?:\+|%|\.format\()|`[^`]*\$\{)"
                   r"[^)]*\b(?:SELECT|INSERT|UPDATE|DELETE|WHERE)\b", re.IGNORECASE)
_AUTH_BYPASS = re.compile(r"\b(?:verify\s*=\s*False|rejectUnauthorized\s*:\s*false|CSRF_ENABLED\s*=\s*False|"
                          r"@csrf_exempt|AllowAny|permission_classes\s*=\s*\[\s*\]|skip_before_action\s+:authenticate|"
                          r"withoutMiddleware\(\s*['\"]auth)", re.IGNORECASE)


def _py_body_kind(sym: Symbol) -> tuple[str, str] | None:
    """Classify a Python function body as stub / constant return / sleep-only."""
    try:
        node = ast.parse(_dedent(sym.body)).body[0]
    except (SyntaxError, IndexError):
        return None
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    body = [s for s in node.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)
                                         and isinstance(s.value.value, str))]
    if not body:
        return "stub", "function body is only a docstring"
    if all(isinstance(s, ast.Pass) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)
                                       and s.value.value is Ellipsis) for s in body):
        return "stub", "function body is `pass`/`...`"
    if len(body) == 1 and isinstance(body[0], ast.Raise) and body[0].exc is not None and \
            "NotImplemented" in ast.unparse(body[0].exc):
        return "stub", "function only raises NotImplementedError"
    params = {a.arg for a in node.args.args} - {"self", "cls", "request", "req"}
    if len(body) == 1 and isinstance(body[0], ast.Return) and body[0].value is not None:
        try:
            ast.literal_eval(body[0].value)
            is_literal = True
        except (ValueError, SyntaxError, TypeError):
            is_literal = False
        used = {n.id for n in ast.walk(body[0].value) if isinstance(n, ast.Name)}
        if is_literal and params and not (params & used):
            return "hardcoded_return", f"returns a constant `{ast.unparse(body[0].value)[:80]}` and ignores its inputs"
    if all(isinstance(s, ast.Expr) and isinstance(s.value, (ast.Call, ast.Await)) and
           re.search(r"sleep", ast.unparse(s.value)) for s in body):
        return "stub", "function body only sleeps"
    return None


def _dedent(code: str) -> str:
    lines = code.splitlines()
    ind = min((len(ln) - len(ln.lstrip()) for ln in lines if ln.strip()), default=0)
    return "\n".join(ln[ind:] for ln in lines)


def _brace_body_kind(sym: Symbol) -> tuple[str, str] | None:
    all_lines = sym.body.splitlines()
    sig_i = next((k for k, ln in enumerate(all_lines) if not re.match(r"^\s*(?:@|#\[)", ln)), 0)
    sig = all_lines[sig_i] if all_lines else ""
    lines = [strip_comment(ln, sym.language).strip() for ln in all_lines[sig_i + 1:]
             if ln.strip() and not is_comment_line(ln)]
    inner = [ln for ln in lines if ln not in ("}", "};", "end", "{")]
    if sym.kind in ("function", "component") and not inner and "{" in sym.body and "=>" not in sig:
        return "stub", "function body is empty"
    if len(inner) == 1:
        m = re.match(r"^return\s+(.+?);?$", inner[0])
        if m:
            val = m.group(1).strip()
            literal = re.fullmatch(r"(?:true|false|null|nil|None|\d+(?:\.\d+)?|['\"][^'\"]*['\"]|\[\s*\]|\{\s*\}|"
                                   r"\{\s*['\"]?\w+['\"]?\s*:\s*(?:true|false|['\"][^'\"]*['\"]|\d+)\s*\}|"
                                   r"\[\s*['\"]?\w+['\"]?\s*=>\s*(?:true|false|['\"][^'\"]*['\"]|\d+)\s*\])", val)
            if literal and re.search(r"\(\s*[^)\s]", sig):
                return "hardcoded_return", f"returns a constant `{val[:80]}` and ignores its inputs"
        if _SLEEP_ONLY.match(inner[0]):
            return "stub", "function body only sleeps"
    return None


def analyse_placeholders(ws: Workspace, idx: CodeIndex, changed: list[Symbol]) -> list[Finding]:
    findings: list[Finding] = []
    for s in changed:
        kind = _py_body_kind(s) if s.language == "python" else _brace_body_kind(s)
        if kind:
            findings.append(Finding(kind=kind[0], severity="blocking", path=s.path, line=s.start, symbol=s.name,
                                    detail=f"`{s.name}` {kind[1]}.", source="static"))
        for off, ln in enumerate(s.body.splitlines()):
            if _NOT_IMPL.search(strip_comment(ln, s.language)) and not (kind and kind[0] == "stub"):
                findings.append(Finding(kind="stub", severity="blocking", path=s.path, line=s.start + off,
                                        symbol=s.name, text=ln.strip()[:200],
                                        detail=f"`{s.name}` contains a not-implemented branch.", source="static"))
            m = _TODO.search(ln)
            if m:
                findings.append(Finding(kind="todo", severity="major", path=s.path, line=s.start + off, symbol=s.name,
                                        text=ln.strip()[:200], source="static",
                                        detail=f"Unresolved marker in `{s.name}`: {m.group(1).strip()[:120] or 'TODO'}"))
            code = strip_comment(ln, s.language)
            if _FAKE_DATA.search(code):
                findings.append(Finding(kind="hardcoded_data", severity="blocking", path=s.path, line=s.start + off,
                                        symbol=s.name, text=ln.strip()[:200], source="static",
                                        detail=f"`{s.name}` uses mock/fake/placeholder data in production code."))
            if _DISABLED.match(code):
                findings.append(Finding(kind="disabled_code", severity="blocking", path=s.path, line=s.start + off,
                                        symbol=s.name, text=ln.strip()[:200], source="static",
                                        detail=f"`{s.name}` contains a branch that can never run (`if False`)."))
        fi = idx.files.get(s.path)
        dead = sorted(n for n in (fi.unreachable_lines if fi else []) if s.start <= n <= s.end)
        if dead:
            findings.append(Finding(kind="unreachable", severity="major", path=s.path, line=dead[0], symbol=s.name,
                                    text=ws.files[s.path].line(dead[0]).strip()[:200], source="static",
                                    detail=f"{len(dead)} line(s) in `{s.name}` follow an unconditional "
                                           "return/raise/throw and never run."))

    # Changed-line checks that do not need a symbol (module-level code, templates, config).
    for fv in ws.files.values():
        if fv.role not in ("source", "template", "config") or not fv.changed_lines:
            continue
        for n in sorted(fv.changed_lines):
            ln = fv.line(n)
            code = strip_comment(ln, fv.language)
            if _SECRET.search(ln):
                findings.append(Finding(kind="hardcoded_secret", severity="blocking", path=fv.path, line=n,
                                        text="[redacted]", detail="Live credential or private key committed.",
                                        source="static"))
            if fv.role == "source" and _SQLI.search(code):
                findings.append(Finding(kind="sql_injection", severity="blocking", path=fv.path, line=n,
                                        text=ln.strip()[:200], source="static",
                                        detail="SQL built by string interpolation/concatenation."))
            if fv.role == "source" and _AUTH_BYPASS.search(code):
                findings.append(Finding(kind="security_bypass", severity="major", path=fv.path, line=n,
                                        text=ln.strip()[:200], source="static",
                                        detail="Change disables a security control (TLS verify, CSRF, auth)."))
            if _NOOP_UI.search(code):
                findings.append(Finding(kind="dead_ui_action", severity="major", path=fv.path, line=n,
                                        text=ln.strip()[:200], source="static",
                                        detail="UI control is wired to a no-op handler or `#` link."))
    # De-duplicate (same kind, path, line)
    seen: set[tuple[str, str, int | None]] = set()
    unique = []
    for f in findings:
        k = (f.kind, f.path, f.line)
        if k not in seen:
            seen.add(k)
            unique.append(f)
    return unique
