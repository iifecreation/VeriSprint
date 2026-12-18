"""Dependency and integration verification.

- imports used by changed code must resolve to a workspace module or a declared
  dependency (when the manifest is available);
- calls to names that are defined nowhere are reported when the snapshot is complete;
- a changed function whose behaviour is a thin pass-through to an external
  package is flagged `external_delegation`: the behaviour lives in code the
  engine cannot inspect, so code evidence alone cannot prove the criterion.
Absent manifests or an incomplete snapshot yield *no* finding (unknown), never
a pass.
"""
from __future__ import annotations

import ast
import builtins
import json
import re
import sys

from app.verification.v3.changes import Workspace
from app.verification.v3.model import Finding, Symbol
from app.verification.v3.reachability import _resolve_import
from app.verification.v3.symbols import CodeIndex

_NODE_BUILTINS = frozenset(["assert", "buffer", "child_process", "cluster", "crypto", "dgram", "dns", "events", "fs", "http", "http2", "https", "net", "os", "path", "perf_hooks", "process", "querystring", "readline", "stream", "string_decoder", "timers", "tls", "url", "util", "v8", "vm", "worker_threads", "zlib"])


def _declared(ws: Workspace) -> dict[str, set[str]]:
    """language -> declared package names (normalised), only for manifests present."""
    out: dict[str, set[str]] = {}
    for fv in ws.files.values():
        name = fv.path.rsplit("/", 1)[-1]
        text = fv.text
        if name == "package.json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            pk = out.setdefault("js", set())
            for sect in ("dependencies", "peerDependencies", "optionalDependencies"):
                pk |= set((data.get(sect) or {}).keys())
            out.setdefault("js_dev", set()).update((data.get("devDependencies") or {}).keys())
        elif name == "pyproject.toml" or name.startswith("requirements") or name in ("setup.py", "setup.cfg", "Pipfile"):
            pk = out.setdefault("py", set())
            for m in re.finditer(r"^\s*['\"]?([A-Za-z0-9_.\-]+)\s*(?:\[[^\]]*\])?\s*(?:[<>=!~;].*)?['\"]?,?\s*$", text, re.MULTILINE):
                pk.add(m.group(1).lower().replace("-", "_"))
            for m in re.finditer(r"['\"]([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?\s*[<>=!~]", text):
                pk.add(m.group(1).lower().replace("-", "_"))
        elif name == "composer.json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            out.setdefault("php", set()).update((data.get("require") or {}).keys())
        elif name == "go.mod":
            out.setdefault("go", set()).update(re.findall(r"^\s*(?:require\s+)?([\w.\-]+/[\w.\-/]+)\s+v", text, re.MULTILINE))
    return out


_PY_IMPORT_ALIASES = {"yaml": "pyyaml", "jwt": "pyjwt", "dateutil": "python_dateutil", "bs4": "beautifulsoup4",
                      "PIL": "pillow", "sklearn": "scikit_learn", "dotenv": "python_dotenv", "github": "pygithub"}


def analyse_dependencies(ws: Workspace, idx: CodeIndex, changed: list[Symbol]) -> list[Finding]:
    findings: list[Finding] = []
    declared = _declared(ws)
    paths = set(ws.files)
    defined_names = {s.name for s in idx.all_symbols()}
    changed_files = {s.path for s in changed}
    for path in changed_files:
        fi = idx.files.get(path)
        if not fi:
            continue
        for spec in fi.imports.values():
            if _resolve_import(spec, path, paths):
                continue
            if fi.language == "python":
                top = spec.lstrip(".").split(".")[0]
                if spec.startswith(".") or top in sys.stdlib_module_names:
                    continue
                local_pkg = any(p.startswith(top + "/") or p == top + ".py" for p in paths)
                if local_pkg:
                    if ws.snapshot_complete:
                        findings.append(Finding(kind="missing_module", severity="blocking", path=path, line=None,
                                                source="deps", detail=f"`{spec}` is imported but does not exist."))
                    continue
                if "py" in declared:
                    norm = _PY_IMPORT_ALIASES.get(top, top).lower().replace("-", "_")
                    if norm not in declared["py"]:
                        findings.append(Finding(kind="undeclared_dependency", severity="major", path=path, line=None,
                                                source="deps", detail=f"Imports `{top}` which no Python manifest declares."))
            elif fi.language in ("javascript", "typescript"):
                if spec.startswith((".", "@/", "~/")):
                    if ws.snapshot_complete:
                        findings.append(Finding(kind="missing_module", severity="blocking", path=path, line=None,
                                                source="deps", detail=f"`{spec}` is imported but does not exist."))
                    continue
                pkg = "/".join(spec.split("/")[:2]) if spec.startswith("@") else spec.split("/")[0]
                if pkg.removeprefix("node:") in _NODE_BUILTINS:
                    continue
                if "js" in declared and pkg not in declared["js"]:
                    dev = pkg in declared.get("js_dev", set())
                    findings.append(Finding(
                        kind="undeclared_dependency", severity="minor" if dev else "major", path=path, line=None,
                        source="deps", detail=(f"Production code imports `{pkg}`, declared only as a devDependency."
                                               if dev else f"Imports `{pkg}` which package.json does not declare.")))
    # Undefined bare calls (Python only, complete snapshots only)
    if ws.snapshot_complete:
        bi = set(dir(builtins))
        for s in changed:
            if s.language != "python":
                continue
            fi = idx.files.get(s.path)
            try:
                tree = ast.parse(_dedent(s.body))
            except SyntaxError:
                continue
            local_assigned = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            local_assigned |= {a.arg for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef,
                                                                               ast.Lambda)) for a in n.args.args}
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
                    nm = n.func.id
                    if nm in bi or nm in defined_names or nm in local_assigned or (fi and nm in fi.imports):
                        continue
                    findings.append(Finding(kind="undefined_reference", severity="blocking", path=s.path,
                                            line=s.start + n.lineno - 1, symbol=s.name, source="deps",
                                            detail=f"`{s.name}` calls `{nm}`, which is not defined or imported anywhere."))
    # External delegation: thin wrapper around an imported external call.
    for s in changed:
        fi = idx.files.get(s.path)
        if not fi or s.language != "python":
            continue
        try:
            fn = ast.parse(_dedent(s.body)).body[0]
        except (SyntaxError, IndexError):
            continue
        body = [b for b in getattr(fn, "body", []) if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant))]
        if len(body) == 1 and isinstance(body[0], (ast.Return, ast.Expr)) and isinstance(getattr(body[0], "value", None), (ast.Call, ast.Await)):
            value = body[0].value
            call = value.value if isinstance(value, ast.Await) else value
            if not isinstance(call, ast.Call):
                continue
            root = call.func
            while isinstance(root, ast.Attribute):
                root = root.value
            if isinstance(root, ast.Name) and root.id in fi.imports:
                spec = fi.imports[root.id]
                if not _resolve_import(spec, s.path, paths) and spec.split(".")[0] not in sys.stdlib_module_names:
                    findings.append(Finding(kind="external_delegation", severity="major", path=s.path, line=s.start,
                                            symbol=s.name, source="deps",
                                            detail=f"`{s.name}` only delegates to external `{spec}`; that behaviour "
                                                   "is not in the inspected code."))
    return findings


def _dedent(code: str) -> str:
    lines = code.splitlines()
    ind = min((len(ln) - len(ln.lstrip()) for ln in lines if ln.strip()), default=0)
    return "\n".join(ln[ind:] for ln in lines)
