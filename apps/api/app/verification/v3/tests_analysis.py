"""Test quality and meaningful-assertion analysis (root cause RC2-4).

A test counts as evidence for a symbol only when it *exercises* that symbol:
it calls it (directly or through a production call chain) or it requests a
route registered to it. Token overlap between a test name and a criterion is
never enough. A test is meaningful only when it has a real assertion, is not
skipped, does not replace the subject with a mock, and does not just compare
output with the criterion's own prose.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field

from app.verification.v3.changes import FileView, Workspace
from app.verification.v3.lang import IDENT_RE, mask_strings, stems, strip_comment
from app.verification.v3.model import Obligation, Symbol, TestAssessment, TestRunResult
from app.verification.v3.reachability import CallResolver
from app.verification.v3.symbols import CodeIndex

_ASSERT = re.compile(r"\bassert\w*\b|\bexpect\s*\(|\.should\b|\bshould\s*\(|pytest\.raises|assertRaises|"
                     r"\bt\.(?:Error|Errorf|Fatal|Fatalf|Fail)\b|\brequire\.\w+\(|\bassert\.\w+\(|toThrow|rejects\.|"
                     r"\$this->assert\w+|\$this->expect\w*|->assert\w+\(|\bexpect\b.*\bto\b|\bverify\s*\(")
_TAUTOLOGY = re.compile(r"\bassert\s+(?:True|1|not\s+False)\s*(?:#.*)?$|\bassert\s+(?P<a>\w+)\s*==\s*(?P=a)\s*$|"
                        r"expect\s*\(\s*(?:true|1)\s*\)\s*\.\s*(?:toBe|toEqual|toBeTruthy)\s*\(\s*(?:true|1)?\s*\)|"
                        r"assert(?:True|Equals?)\s*\(\s*(?:true|True|1)\s*(?:,\s*(?:true|True|1))?\s*\)|"
                        r"\$this->assertTrue\s*\(\s*true\s*\)|expect\s*\(\s*(?P<b>\w+)\s*\)\s*\.toBe\(\s*(?P=b)\s*\)")
_SKIP = re.compile(r"@pytest\.mark\.(?:skip|xfail)\b|@unittest\.skip|@skip\b|\b(?:it|test|describe)\.(?:skip|todo)\s*\(|"
                   r"\bx(?:it|test|describe)\s*\(|\bt\.Skip\w*\(|markTestSkipped|\bpending\b|@Disabled|@Ignore")
# An HTTP request issued by a test: `client.post(f"/wishlist/{id}/add/")`, `$this->actingAs($u)->delete('/pages/1')`,
# `request(app).get('/projects')`, `fetch("/api/x")`, `page.goto('/login')`.
_HTTP_CALL = re.compile(r"(?:(?:\.|->)\s*(?P<verb>get|post|put|patch|delete|head|options|getJson|postJson|putJson|"
                        r"patchJson|deleteJson|json|request|goto|visit|call)|\b(?:fetch|axios|request|http\.\w+))\s*\(\s*"
                        r"(?:['\"`](?P<method>GET|POST|PUT|PATCH|DELETE)['\"`]\s*,\s*)?[fFrRbB]?['\"`](?P<path>[^'\"`\s]*/[^'\"`\s]*)['\"`]",
                        re.IGNORECASE)
_PARAM_SEG = ("<", ":", "{", "[", "$")


def _is_param(seg: str) -> bool:
    return seg.startswith(_PARAM_SEG) or seg.endswith((">", "}", "]"))


def _segments_match(route: list[str], request: list[str]) -> bool:
    """Does a registered route match the tail of a requested path? Params on either side are wildcards
    (a test's `{product.id}` / `${id}` is an interpolated value), but at least one literal segment must agree."""
    if not route or len(route) > len(request):
        return False
    tail = request[-len(route):]
    literal_hit = False
    for r, t in zip(route, tail, strict=True):
        if _is_param(r) or _is_param(t):
            continue
        if r != t:
            return False
        literal_hit = True
    return literal_hit


_PY_MOCK_TARGET = re.compile(r"(?:patch(?:\.object)?|mocker\.patch(?:\.object)?|monkeypatch\.setattr)\s*\(\s*"
                             r"(?:['\"]([\w.]+)['\"]|[\w.]+\s*,\s*['\"](\w+)['\"])")
_JS_MOCK = re.compile(r"(?:jest|vi)\.(?:mock|doMock)\s*\(\s*['\"]([^'\"]+)['\"]|(?:jest|vi)\.spyOn\s*\(\s*\w+\s*,\s*"
                      r"['\"](\w+)['\"]\s*\)\s*\.\s*mock\w+|\b(\w+)\s*\.\s*mock(?:ReturnValue|ResolvedValue|"
                      r"Implementation)\w*\s*\(|\bmock\s*\(\s*(\w+)\s*\)\s*\.\s*(?:returns?|return_value)")
_TEST_BLOCK_JS = re.compile(r"^\s*(?:it|test)(?:\.(skip|only|todo|each\([^)]*\)))?\s*\(\s*(['\"`])(.+?)\2")
_TEST_BLOCK_X = re.compile(r"^\s*x(?:it|test)\s*\(\s*(['\"`])(.+?)\1")
_TEST_FN_OTHER = re.compile(r"^\s*(?:public\s+)?(?:async\s+)?(?:function|func|def|fun|void)\s+(test\w*|Test\w*)\s*\(|"
                            r"^\s*it\s+['\"](.+?)['\"]\s+do\b|^\s*(?:public\s+)?function\s+(\w+)\s*\(.*$")


@dataclass
class _Case:
    name: str
    path: str
    line: int
    body: str
    language: str | None
    decorators: str = ""
    skipped: bool = False
    js_marked_skip: bool = False
    php_test_annotation: bool = False
    preamble: str = ""            # file-level setup (mocks) that applies to every case in the file


@dataclass
class TestReport:
    assessments: list[TestAssessment] = field(default_factory=list)
    flags_forced: set[str] = field(default_factory=set)


def _brace_end(lines: list[str], i: int) -> int:
    """Last line of the block starting at line i. The block is open once a `{` is seen (a signature such as
    `function test_x(): void` balances its parens before the body starts on the next line)."""
    depth, opened = 0, False
    for j in range(i, len(lines)):
        for ch in mask_strings(lines[j]):
            if ch in "{(":
                depth += 1
                opened = opened or ch == "{"
            elif ch in "})":
                depth -= 1
        if opened and depth <= 0:
            return j
        if not opened and depth <= 0 and j > i and lines[j].strip() and not lines[j].strip().startswith("{"):
            return max(j - 1, i)   # one-line form with no braces at all
    return len(lines) - 1


def _cases_python(fv: FileView) -> list[_Case]:
    try:
        tree = ast.parse(fv.text)
    except SyntaxError:
        return []
    out: list[_Case] = []
    module_level = "\n".join(ast.unparse(n) for n in tree.body if not isinstance(
        n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            decos = "\n".join("@" + ast.unparse(d) for d in node.decorator_list)
            end = getattr(node, "end_lineno", node.lineno) or node.lineno
            out.append(_Case(node.name, fv.path, node.lineno, "\n".join(fv.lines[node.lineno - 1:end]), "python",
                             decos, preamble=module_level))
    return out


def _cases_brace(fv: FileView) -> list[_Case]:
    out: list[_Case] = []
    lines = fv.lines
    first_case = None
    for i, ln in enumerate(lines):
        m = _TEST_BLOCK_JS.match(ln)
        mx = _TEST_BLOCK_X.match(ln)
        mo = None if (m or mx) else _TEST_FN_OTHER.match(ln)
        if not (m or mx or mo):
            continue
        if mo:
            name = next(g for g in mo.groups() if g)
            is_php_method = mo.group(3) is not None
            annotated = is_php_method and any("@test" in lines[k] for k in range(max(0, i - 3), i))
            if is_php_method and not annotated and not name.lower().startswith("test"):
                continue
        else:
            name = (m.group(3) if m else mx.group(2))  # type: ignore[union-attr]
        end = _brace_end(lines, i) if fv.language != "ruby" else next(
            (k for k in range(i + 1, len(lines)) if lines[k].strip() == "end"
             and len(lines[k]) - len(lines[k].lstrip()) == len(ln) - len(ln.lstrip())), len(lines) - 1)
        first_case = i if first_case is None else first_case
        out.append(_Case(name, fv.path, i + 1, "\n".join(lines[i:end + 1]), fv.language,
                         decorators="\n".join(lines[max(0, i - 2):i]),
                         js_marked_skip=bool(mx or (m and m.group(1) in ("skip", "todo")))))
    pre = "\n".join(lines[:first_case]) if first_case else ""
    for c in out:
        c.preamble = pre
    return out


def _calls(body: str, language: str | None) -> set[str]:
    code = "\n".join(mask_strings(strip_comment(ln, language)) for ln in body.splitlines()[1:])
    return set(re.findall(r"([A-Za-z_$][\w$]*)\s*\(", code)) | set(re.findall(r"::(\w+)\s*\(", code)) | \
        set(re.findall(r"->(\w+)\s*\(", code))


_VERBS = ("get", "post", "put", "patch", "delete", "head", "options")
_REG_VERB = re.compile(r"(?:\.|::|->|@\w+\.|\b)(get|post|put|patch|delete)\s*\(|methods\s*=\s*\[\s*['\"](\w+)", re.IGNORECASE)
_ROUTE_NOISE = frozenset({"get", "post", "put", "patch", "delete", "head", "options", "Route", "router", "app", "path",
                          "re_path", "url", "middleware", "name", "class", "api", "views", "include"})


def _http_verb(call: str | None) -> str | None:
    if not call:
        return None
    v = call.lower().replace("json", "")
    return v if v in _VERBS else None


def _route_handlers(ws: Workspace, idx: CodeIndex, path: str, extra: list[Symbol], verb: str | None = None) -> set[str]:
    """Symbols registered on a route matching `path` (literal segments must match, params are wildcards)."""
    clean = path.split("?")[0].rstrip("/") or "/"
    segs = [x for x in clean.split("/") if x]
    out: set[str] = set()
    for fv in ws.by_role("source"):
        for i, ln in enumerate(fv.lines):
            routes = [m.group(1) for m in re.finditer(r"['\"`](/[^'\"`\s]*)['\"`]", ln)]
            # Django/DRF: path("coupons/apply/", views.apply_coupon) - no leading slash
            routes += ["/" + m.group(1).strip("^$") for m in
                       re.finditer(r"\b(?:re_)?path\s*\(\s*r?['\"]\^?([^'\"]*)['\"]", ln)]
            for route in routes:
                rsegs = [x for x in route.split("/") if x]
                if not _segments_match(rsegs, segs):
                    continue
                rv = _REG_VERB.search(ln)
                reg_verb = (rv.group(1) or rv.group(2) or "").lower() if rv else None
                if verb and reg_verb in _VERBS and reg_verb != verb:
                    continue   # GET /pages/{page} does not handle DELETE /pages/1
                # the registration line plus an inline handler body that starts on it
                end = _brace_end(fv.lines, i) if ln.rstrip().endswith(("{", "=>", "(")) else i
                block = "\n".join(fv.lines[i:end + 1])
                names = (set(IDENT_RE.findall(mask_strings(block))) - _ROUTE_NOISE) | \
                    set(re.findall(r"['\"](\w+)['\"]", ln))
                for s in idx.all_symbols() + extra:
                    if s.name in names and not s.is_test and s.kind != "module" or s.kind == "module" and s.path == fv.path and s.start <= i + 1 <= s.end:
                        out.add(s.key)
    # Framework conventions: Next.js app/api/x/route.ts handles /api/x
    for s in idx.all_symbols():
        m = re.search(r"(?:^|/)app(/.*)?/route\.(?:ts|js)$", s.path) or re.search(r"(?:^|/)pages(/api/.+)\.(?:ts|js)$", s.path)
        if m and (m.group(1) or "/").rstrip("/") == clean:
            out.add(s.key)
    return out


def _prose_echo(text: str, obligations: list[Obligation]) -> bool:
    strings = re.findall(r"['\"`]([^'\"`]{18,})['\"`]", text)
    for st in strings:
        if len(st.split()) < 4:
            continue
        st_stems = stems(st)
        for ob in obligations:
            ob_stems = set(ob.tokens)
            if ob_stems and len(st_stems & ob_stems) >= max(2, int(0.6 * min(len(ob_stems), len(st_stems)))):
                return True
    return False


def analyse_tests(ws: Workspace, idx: CodeIndex, changed: dict[str, Symbol], obligations: list[Obligation],
                  test_runs: list[TestRunResult], production_callers: dict[str, set[str]],
                  resolver: CallResolver | None = None) -> TestReport:
    """Assess every test case in the workspace and record which changed symbols it exercises.

    `production_callers[key]` = keys of changed symbols reachable from that production symbol through resolved
    calls (lets a test that calls an entry function count as exercising the helpers it calls). A test's own calls
    are resolved against its imports; a call matching several same-named definitions credits none of them.
    """
    report = TestReport()
    changed_by_name: dict[str, list[str]] = {}
    for k, s in changed.items():
        changed_by_name.setdefault(s.name, []).append(k)
    runs_by_name = {r.name: r for r in test_runs}
    for fv in ws.by_role("test"):
        report.flags_forced |= set(re.findall(r"(?:settings|config|flags|features)\.(\w+)\s*=\s*(?:True|true|1)", fv.text))
        cases = _cases_python(fv) if fv.language == "python" else _cases_brace(fv)
        for c in cases:
            code_lines = [strip_comment(ln, c.language) for ln in c.body.splitlines()[1:]]
            code = "\n".join(code_lines)
            calls = _calls(c.body, c.language)
            exercised: set[str] = set()
            for name in calls:
                if resolver is None:
                    targets = [k for k in changed_by_name.get(name, [])]
                else:
                    targets = [sym.key for sym, amb in resolver.resolve(name, fv.path) if not amb]
                for k in targets:
                    if k in changed:
                        exercised.add(k)
                    exercised |= production_callers.get(k, set())
            for m in _HTTP_CALL.finditer(c.body):
                for hk in _route_handlers(ws, idx, m.group("path"), list(changed.values()),
                                          (m.group("method") or "").lower() or _http_verb(m.group("verb"))):
                    exercised.add(hk)
                    exercised |= production_callers.get(hk, set())
            mocked: set[str] = set()
            for m in _PY_MOCK_TARGET.finditer(c.decorators + "\n" + c.body + "\n" + c.preamble):
                target = m.group(1) or m.group(2) or ""
                mocked.add(target.split(".")[-1])
            for m in _JS_MOCK.finditer(c.body + "\n" + c.preamble):
                if m.group(1):   # jest.mock('./coupons') mocks every export of that module
                    mod = m.group(1).split("/")[-1].split(".")[0]
                    mocked |= {s.name for s in changed.values() if s.path.rsplit("/", 1)[-1].split(".")[0] == mod}
                mocked |= {g for g in m.groups()[1:] if g}
            exercised_names = {k.split("::")[1].split("@")[0] for k in exercised}
            has_assert = bool(_ASSERT.search(code))
            non_taut = [ln for ln in code_lines if _ASSERT.search(ln) and not _TAUTOLOGY.search(ln.strip())]
            run = runs_by_name.get(c.name)
            if c.skipped or c.js_marked_skip or _SKIP.search(c.decorators) or (run and run.outcome == "skipped"):
                quality, reason = "skipped", "test is skipped/xfail/todo and never runs"
            elif exercised_names and exercised_names <= mocked:
                quality, reason = "mocked_subject", (f"test replaces {sorted(exercised_names & mocked)} with a mock, "
                                                     "so the real implementation is never executed")
            elif not has_assert:
                quality, reason = "no_assertion", "test has no assertion"
            elif not non_taut:
                quality, reason = "tautological", "test only contains assertions that are always true"
            elif _prose_echo("\n".join(non_taut), obligations):
                quality, reason = "echo_assertion", ("assertion compares the result with the requirement's own wording, "
                                                     "not with an observable value")
            elif not exercised:
                quality, reason = "no_subject_call", "test does not call or request any changed production code"
            else:
                quality, reason = "meaningful", "asserts on behaviour of changed code"
            report.assessments.append(TestAssessment(
                name=c.name, path=c.path, line=c.line, quality=quality, exercised=sorted(exercised), reason=reason,
                executed=run.outcome if run else None,
            ))
    return report
