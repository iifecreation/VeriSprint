"""Frontend-to-backend wiring: does a changed client call an API route that exists?

A button whose handler calls `fetch('/api/discounts')` looks complete in review even when no route serves
`/api/discounts`: the page renders, the handler runs, and the request fails only at runtime. This stage builds
the repository's route table from the frameworks it recognises and reports each relative API call in changed
code that no route can serve.

Route sources:
  * Next.js App Router `route.(ts|js)` files (exported GET/POST/... functions) and `pages/api/**`;
  * Express / Fastify / Hono / Koa-router style `x.get('/path', ...)` registrations;
  * FastAPI / Flask decorators `@x.get('/path')`, `@x.route('/path', methods=[...])`;
  * Django `path('x/')`, Laravel `Route::get('/x')`, Rails `get '/x'`.

Matching is deliberately loose so it errs towards "served": dynamic segments on either side (`[id]`, `:id`, `{id}`,
`<id>`, `${...}`) match anything, a route may sit under an unknown mount prefix (the route's path may be a suffix
of the call's), and calls with a method mismatch are only flagged when both methods are known. A finding is raised
only when the repository snapshot is complete, at least one route was recognised, and nothing in configuration
proxies the path elsewhere (Next `rewrites`, dev-server `proxy`); otherwise the route may simply not be visible.
"""
from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass

from app.verification.v3.changes import Workspace
from app.verification.v3.lang import strip_comment
from app.verification.v3.model import Finding, Symbol

_METHODS = ("get", "post", "put", "patch", "delete")
_NEXT_ROUTE_FILE = re.compile(r"(?:^|/)(?:src/)?app/(?P<route>(?:[^/]+/)*)route\.(?:ts|js|tsx|jsx)$")
_NEXT_PAGES_API = re.compile(r"(?:^|/)(?:src/)?pages/(?P<route>api/.+?)(?:/index)?\.(?:ts|js|tsx|jsx)$")
_NEXT_HANDLER = re.compile(r"export\s+(?:async\s+)?(?:function\s+|const\s+)(GET|POST|PUT|PATCH|DELETE)\b")
_CALL_REG = re.compile(r"\b\w+\s*\.\s*(get|post|put|patch|delete|all|route)\s*\(\s*['\"`](/[^'\"`]*)['\"`]")
_DECORATOR_REG = re.compile(r"@\w+\s*\.\s*(get|post|put|patch|delete|route|api_route)\s*\(\s*['\"](/[^'\"]*)['\"]"
                            r"(?:[^)]*methods\s*=\s*\[([^\]]*)\])?")
_DJANGO_REG = re.compile(r"\b(?:re_)?path\s*\(\s*r?['\"]\^?([^'\"]*)['\"]")
_LARAVEL_REG = re.compile(r"\bRoute::(get|post|put|patch|delete|any|match|resource|apiResource)\s*\(\s*['\"]([^'\"]+)['\"]")
_RAILS_REG = re.compile(r"^\s*(get|post|put|patch|delete)\s+['\"](/[^'\"]*)['\"]", re.MULTILINE)

_CLIENT_CALL = re.compile(
    r"\b(?:fetch|\$fetch|ofetch|useSWR|useFetch|axios(?:\.(get|post|put|patch|delete))?|"
    r"(?:api|http|client|ky)\.(get|post|put|patch|delete))\s*\(\s*(['\"`])(/[^'\"`?#]*)")
_FETCH_METHOD = re.compile(r"method\s*:\s*['\"](\w+)['\"]", re.IGNORECASE)
_PROXY = re.compile(r"\brewrites\b|\"rewrites\"|\bproxy\s*[:=]|createProxyMiddleware|http-proxy|\[\[redirects\]\]|"
                    r"\bproxy_pass\b|\breverse_proxy\b|^/api/\S*\s+https?://", re.MULTILINE)

Route = tuple[str | None, list[str]]   # (method or None for any, path segments)


def _segments(path: str) -> list[str]:
    out = []
    for seg in path.strip("/").split("/"):
        if not seg:
            continue
        if re.fullmatch(r"\[\[?\.{0,3}[^\]]+\]?\]|:\w+\??|\{[^}]+\}|<[^>]+>|\$\{[^}]*\}|\(\?P<\w+>[^)]+\)", seg) or "${" in seg:
            out.append("*")
        else:
            out.append(seg.lower())
    return out


@dataclass(frozen=True)
class RouteDef:
    method: str | None       # lower-case verb, or None for any
    segs: list[str]          # normalised segments ("*" for parameters)
    path: str                # the route as written
    file: str
    line: int
    framework: str


def _line_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def located_routes(ws: Workspace) -> list[RouteDef]:
    """Every route registration the recognised frameworks declare, with where it is declared."""
    routes: list[RouteDef] = []
    for path, fv in ws.files.items():
        if fv.role != "source":
            continue
        m = _NEXT_ROUTE_FILE.search(path)
        if m:
            segs = [s for s in m.group("route").split("/") if s and not (s.startswith("(") and s.endswith(")"))]
            if not any(s.startswith("_") for s in segs):
                raw = "/" + "/".join(segs)
                handlers = list(_NEXT_HANDLER.finditer(fv.text))
                if not handlers:
                    routes.append(RouteDef(None, _segments("/".join(segs)), raw, path, 1, "nextjs"))
                for h in handlers:
                    routes.append(RouteDef(h.group(1).lower(), _segments("/".join(segs)), raw, path,
                                           _line_at(fv.text, h.start()), "nextjs"))
            continue
        m = _NEXT_PAGES_API.search(path)
        if m:
            routes.append(RouteDef(None, _segments(m.group("route")), "/" + m.group("route"), path, 1, "nextjs"))
            continue
        text = "\n".join(strip_comment(ln, fv.language) for ln in fv.lines)
        for c in _CALL_REG.finditer(text):
            verb, p = c.group(1), c.group(2)
            routes.append(RouteDef(verb if verb in _METHODS else None, _segments(p), p, path,
                                   _line_at(text, c.start()), "express-style"))
        for d in _DECORATOR_REG.finditer(text):
            verb, p, methods = d.group(1), d.group(2), d.group(3)
            line = _line_at(text, d.start())
            if verb in _METHODS:
                routes.append(RouteDef(verb, _segments(p), p, path, line, "decorator"))
            else:
                found = [x.lower() for x in re.findall(r"['\"](\w+)['\"]", methods or "")]
                routes += [RouteDef(x, _segments(p), p, path, line, "decorator") for x in found] or \
                    [RouteDef(None, _segments(p), p, path, line, "decorator")]
        for d in _DJANGO_REG.finditer(text):
            p = d.group(1)
            routes.append(RouteDef(None, _segments(p.rstrip("$")), "/" + p.lstrip("^"), path,
                                   _line_at(text, d.start()), "django"))
        for d in _LARAVEL_REG.finditer(text):
            verb, p = d.group(1), d.group(2)
            line = _line_at(text, d.start())
            routes.append(RouteDef(verb if verb in _METHODS else None, _segments(p), p, path, line, "laravel"))
            if verb in ("resource", "apiResource"):
                routes.append(RouteDef(None, _segments(p) + ["*"], p.rstrip("/") + "/{id}", path, line, "laravel"))
        for d in _RAILS_REG.finditer(text):
            verb, p = d.group(1), d.group(2)
            routes.append(RouteDef(verb, _segments(p), p, path, _line_at(text, d.start()), "rails"))
    return routes


def route_table(ws: Workspace) -> list[Route]:
    return [(r.method, r.segs) for r in located_routes(ws)]


def _served(method: str | None, segs: list[str], routes: list[Route]) -> bool:
    for r_method, r_segs in routes:
        if method and r_method and method != r_method:
            continue
        if not r_segs:
            if not segs:
                return True
            continue
        # the route may sit under a mount prefix the table does not record: compare against the call's tail
        for start in range(len(segs) - len(r_segs) + 1):
            tail = segs[start:start + len(r_segs)]
            if start + len(r_segs) != len(segs):
                continue
            if all(a == "*" or b == "*" or a == b for a, b in zip(tail, r_segs, strict=True)):
                return True
    return False


def analyse_api_wiring(ws: Workspace, changed: list[Symbol]) -> tuple[list[Finding], list[str]]:
    """Findings for client API calls in changed code that no route serves, and limitations to disclose."""
    calls: list[tuple[Symbol, int, str | None, str]] = []
    for s in changed:
        if s.language not in ("javascript", "typescript"):
            continue
        fv = ws.files.get(s.path)
        if fv is None:
            continue
        for n in range(s.start, min(s.end, len(fv.lines)) + 1):
            line = strip_comment(fv.line(n), fv.language)
            for m in _CLIENT_CALL.finditer(line):
                verb = (m.group(1) or m.group(2) or "").lower() or None
                if verb is None:
                    window = " ".join(fv.lines[n - 1:n + 4])
                    mm = _FETCH_METHOD.search(window[m.end():m.end() + 300])
                    verb = mm.group(1).lower() if mm else ("get" if "fetch" in m.group(0) else None)
                calls.append((s, n, verb, m.group(4)))
    if not calls:
        return [], []
    if not ws.snapshot_complete:
        return [], [("Frontend API calls were not checked against the route table: the repository snapshot is "
                     "partial, so a serving route may be outside it.")]
    routes = route_table(ws)
    # An empty table is only evidence when the app itself serves same-origin API routes (Next.js); for anything
    # else it means "no recognised server here", and the API may be another service.
    serves_own_api = any(posixpath.basename(p) == "package.json" and re.search(r'"next"\s*:', fv.text)
                         for p, fv in ws.files.items())
    if not routes and not serves_own_api:
        return [], ["Frontend API calls were not checked: no route definitions were recognised in the repository."]
    proxied = any(_PROXY.search(fv.text) for fv in ws.files.values()
                  if re.search(r"(?:next|vite|vue|nuxt|webpack)\.config|setupProxy|proxy|vercel\.json|netlify\.toml|"
                               r"nginx|_redirects|Caddyfile", posixpath.basename(fv.path)))
    if proxied:
        return [], [("Frontend API calls were not checked: configuration proxies or rewrites requests to another "
                     "service.")]
    findings = []
    seen: set[tuple[str, int, str]] = set()
    for s, n, verb, url in sorted(calls, key=lambda c: c[0].end - c[0].start):   # innermost function first
        if (s.path, n, url) in seen:
            continue
        seen.add((s.path, n, url))
        if not _served(verb, _segments(url), routes):
            findings.append(Finding(
                kind="dangling_api_call", severity="blocking", path=s.path, line=n, symbol=s.name,
                detail=f"`{s.name}` calls {verb.upper() + ' ' if verb else ''}{url}, but no route in the repository "
                       "serves that path", source="static"))
    return findings, []
