"""Feature-flag and environment-configuration analysis (root cause RC2-7).

For each changed symbol: is its behaviour gated by a flag/env switch, and what
is that switch's effective value in production configuration? A flag that
cannot be resolved is `unresolved`, which blocks approval just like `disabled`
does — unknown is never treated as on. Tests that force a flag on are recorded
but never change the production answer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.verification.v3.changes import Workspace
from app.verification.v3.lang import strip_comment
from app.verification.v3.model import FLAG_NONE, FLAG_OFF, FLAG_ON, FLAG_UNRESOLVED, Finding, Symbol

_OBJ = r"(?:settings|config|cfg|conf|flags|features|feature_flags|featureFlags|FEATURES|FLAGS|env|app\.config|current_app\.config)"
_GUARDS = [
    # if not settings.X / if (!config.X) / unless Flags.x
    re.compile(rf"\b(?:if|unless)\s*\(?\s*(?:not\s+|!\s*)?{_OBJ}\s*(?:\.\s*|\[\s*['\"])([A-Za-z_][\w]*)"),
    # os.getenv("X") / os.environ.get("X") / process.env.X / env('X') / ENV['X'] / getenv("X")
    re.compile(r"\b(?:os\.getenv|os\.environ\.get|getenv|env|ENV\.fetch)\s*\(\s*['\"]([A-Za-z_][\w]*)['\"]"),
    re.compile(r"\bos\.environ\s*\[\s*['\"]([A-Za-z_][\w]*)['\"]"),
    re.compile(r"\bprocess\.env\.([A-Za-z_][\w]*)"),
    re.compile(r"\bENV\s*\[\s*['\"]([A-Za-z_][\w]*)['\"]"),
    # isEnabled('x') / is_enabled("x") / Feature::active('x') / useFlag('x') / flag_enabled?(:x) / config('features.x')
    re.compile(r"\b(?:is_?[Ee]nabled|isActive|is_active|active|useFlag|useFeature|flag_enabled\??|enabled\?)\s*\(\s*[:'\"]([\w.-]+)"),
    re.compile(r"\bconfig\s*\(\s*['\"]([\w.-]*(?:feature|flag|enable)[\w.-]*)['\"]"),
]
_CONDITIONAL_CONTEXT = re.compile(r"\b(?:if|unless|when|\?|&&|\|\||elif|guard)\b|\?|&&|\|\|")
_FLAGISH = re.compile(r"enable|feature|flag|beta|experiment|rollout|toggle|_on$|disable|kill_?switch", re.IGNORECASE)
_TRUE = r"(?:True|true|1|['\"](?:true|1|on|yes|enabled)['\"]|on|yes)"
_FALSE = r"(?:False|false|0|['\"](?:false|0|off|no|disabled)['\"]|off|no|None|null|nil)"
_PROD_CONFIG = re.compile(r"(?:^|/)(?:\.env(?:\.production|\.prod)?|.*prod[\w.-]*\.(?:py|ya?ml|json|toml|env|ts|js)|"
                          r"settings(?:/base|/production)?\.py|config/[\w/.-]+|values(?:-prod)?\.ya?ml|"
                          r"docker-compose(?:\.prod)?\.ya?ml|k8s/[\w/.-]+|helm/[\w/.-]+|.*\.tf)$", re.IGNORECASE)
_NON_PROD_CONFIG = re.compile(r"(?:^|/)(?:\.env\.(?:example|sample|test|local|dev|development)|"
                              r"\.env(?:\.[\w-]+)*\.(?:example|sample|template|dist)|.*(?:test|dev|local|"
                              r"staging)[\w.-]*\.(?:py|ya?ml|json|toml|env))$", re.IGNORECASE)


@dataclass
class FlagState:
    state: str
    flag: str | None = None
    line: int | None = None
    evidence: str = ""


def _key_variants(key: str) -> list[str]:
    last = key.split(".")[-1]
    upper = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", last).upper().replace("-", "_")
    return sorted({key, last, upper, last.lower()})


def _resolve(key: str, ws: Workspace) -> tuple[str, str]:
    variants = _key_variants(key)
    alt = "|".join(re.escape(v) for v in variants)
    assign = re.compile(rf"(?:^|[\s{{,'\"])(?:{alt})['\"]?\s*(?::\s*\w+\s*)?(?:=|:|=>)\s*(?:\w+\()?\s*(?P<v>{_TRUE}|{_FALSE})\b",
                        re.IGNORECASE | re.MULTILINE)
    getenv_default = re.compile(rf"['\"](?:{alt})['\"]\s*,\s*(?P<v>{_TRUE}|{_FALSE})", re.IGNORECASE)
    nullish_default = re.compile(rf"\.(?:{alt})\s*(?:\?\?|\|\|)\s*(?P<v>{_TRUE}|{_FALSE})", re.IGNORECASE)
    prod_on: list[str] = []
    prod_off: list[str] = []
    default_on: list[str] = []
    default_off: list[str] = []
    needles = [v.lower() for v in variants]
    for fv in ws.files.values():
        if fv.role in ("test", "doc", "lock", "generated"):
            continue
        low = fv.text.lower()
        if not any(n in low for n in needles):
            continue          # every pattern below needs a key variant on the line (case-insensitively)
        nonprod = bool(_NON_PROD_CONFIG.search(fv.path))
        prod = bool(_PROD_CONFIG.search(fv.path)) and not nonprod
        for i, ln in enumerate(fv.lines, start=1):
            code = strip_comment(ln, fv.language)
            for pat in (assign, getenv_default, nullish_default):
                m = pat.search(code)
                if not m:
                    continue
                truthy = bool(re.fullmatch(_TRUE, m.group("v"), re.IGNORECASE))
                where = f"{fv.path}:{i}"
                if nonprod:
                    continue
                (prod_on if truthy else prod_off).append(where) if prod else \
                    (default_on if truthy else default_off).append(where)
    if prod_on:
        return FLAG_ON, f"enabled in production configuration at {prod_on[0]}"
    if prod_off:
        return FLAG_OFF, f"disabled in production configuration at {prod_off[0]}"
    if default_on and not default_off:
        return FLAG_ON, f"defaults on at {default_on[0]}"
    if default_off:
        return FLAG_OFF, f"defaults off at {default_off[0]} and no production configuration enables it"
    return FLAG_UNRESOLVED, ("flag value is not defined in any supplied configuration; "
                             "its production state cannot be established")


def analyse_flags(ws: Workspace, changed: list[Symbol]) -> tuple[dict[str, FlagState], list[Finding]]:
    out: dict[str, FlagState] = {}
    findings: list[Finding] = []
    forced = {m.group(1) for fv in ws.by_role("test") for m in
              re.finditer(rf"{_OBJ}\s*\.\s*([A-Za-z_]\w*)\s*=\s*{_TRUE}|setenv\(\s*['\"](\w+)['\"]", fv.text) if m.group(1)}
    for s in changed:
        state = FlagState(FLAG_NONE)
        for off, ln in enumerate(s.body.splitlines()):
            code = strip_comment(ln, s.language)
            if not _CONDITIONAL_CONTEXT.search(code):
                continue
            for pat in _GUARDS:
                m = pat.search(code)
                if not m:
                    continue
                key = m.group(1)
                if key.upper() in {"DEBUG", "TESTING", "NODE_ENV", "ENV", "ENVIRONMENT", "APP_ENV"}:
                    continue
                st, why = _resolve(key, ws)
                if st == FLAG_UNRESOLVED and not _FLAGISH.search(key):
                    continue  # an ordinary setting (API key, URL), not a feature switch
                state = FlagState(st, key, s.start + off, why)
                break
            if state.state != FLAG_NONE:
                break
        out[s.key] = state
        if state.state in (FLAG_OFF, FLAG_UNRESOLVED):
            findings.append(Finding(
                kind="flag_off" if state.state == FLAG_OFF else "flag_unresolved",
                severity="blocking" if state.state == FLAG_OFF else "major",
                path=s.path, line=state.line, symbol=s.name, source="flags",
                detail=f"`{s.name}` is gated by `{state.flag}`: {state.evidence}."
                       + (" Tests force it on, which does not enable it in production." if state.flag in forced else ""),
            ))
    return out, findings
