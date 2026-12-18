"""Entry-point discovery and production reachability (root causes RC2-1, RC2-3).

A changed symbol is *reachable* only when a chain of references connects it to a
registered production entry point: a route/handler registration, a scheduled
job, an event subscription, a CLI main, a framework file convention, or a
decorated handler. Test code never makes anything reachable. When no chain is
found and the snapshot is incomplete the answer is `unknown`, never `reachable`.

Known approximations (documented in ADR-0008): references are resolved by name
(not by type), route modules that create their own router object are reachable
only when imported/mounted from a reachable module, and dynamic dispatch by
computed strings is not followed. All of them err towards *unknown*.
"""
from __future__ import annotations

import posixpath
import re
from collections import deque
from dataclasses import dataclass, field

from app.verification.v3.changes import Workspace
from app.verification.v3.lang import IDENT_RE, is_comment_line, strip_comment
from app.verification.v3.model import (
    REACH_ENTRYPOINT,
    REACH_REACHABLE,
    REACH_TEST_ONLY,
    REACH_UNKNOWN,
    REACH_UNREFERENCED,
    Symbol,
)
from app.verification.v3.packages import PackageGraph, build_graph, is_monorepo, package_of, package_roots
from app.verification.v3.symbols import FUNCTION_REF, UNTYPED, CodeIndex

_ENTRY_DECORATOR = re.compile(
    r"^@?\s*(?:[\w.]*\b(?:app|router|bp|blueprint|api|routes?|server)\w*\.(?:get|post|put|patch|delete|head|options|"
    r"route|api_route|websocket|middleware|exception_handler|on_event)\b|(?:shared_task|celery\.task|app\.task|\w+\.task|"
    r"dramatiq\.actor|huey\.\w*task|scheduled_job|\w*scheduler\.\w+|cron|periodic_task|receiver|click\.command|"
    r"\w+\.command|\w+\.group|typer\.\w+|admin\.register|register\.\w+|subscriber|listener|consumer|on_message)\b|"
    r"(?:Get|Post|Put|Patch|Delete|Request)Mapping|Scheduled|EventListener|KafkaListener|RabbitListener|"
    r"#\[\s*(?:Route|AsCommand|AsMessageHandler|AsEventListener))",
)

_REGISTRATION_RE = re.compile(
    r"(?:\b(?:re_)?path\s*\(|\burl\s*\(\s*r?['\"]|add_url_rule\s*\(|include_router\s*\(|register_blueprint\s*\(|"
    r"\b(?:app|router|server|api|\w+Router|routes)\s*\.\s*(?:get|post|put|patch|delete|all|use|route|head|options)\s*\(|"
    r"\bRoute::\w+\s*\(|\bGate::(?:define|policy)\s*\(|\$router->\w+\s*\(|"
    r"\bHandleFunc\s*\(|\bHandle\s*\(\s*\"|\b(?:r|e|g|mux|router|engine|group)\.(?:GET|POST|PUT|PATCH|DELETE|Any|Group)\s*\(|"
    r"^\s*(?:get|post|put|patch|delete|resources?|root|match)\s+['\":]|"
    r"\bcron\.schedule\s*\(|\bschedule\.every\b|->(?:job|call|command)\s*\(|beat_schedule|\bscheduler\.add_job\s*\(|"
    r"\.on\s*\(\s*['\"][\w:.-]+['\"]\s*,|addEventListener\s*\(|\.subscribe\s*\(|\.connect\s*\(|\bon[A-Z]\w*\s*\(|"
    r"\bcommand\s*\(\s*['\"]|\bprogram\.command\s*\(|\bqueue\.process\s*\(|\bnew\s+Worker\s*\(|\bregister\w*\s*\()",
)
# Registrations that by themselves make a file part of the running app (the app object's own route table).
_APP_ROOT_REGISTRATION = re.compile(r"\b(?:app|server)\s*\.\s*(?:get|post|put|patch|delete|all|use|route|listen)\s*\(|"
                                    r"\burlpatterns\b|\bRoute::\w+\s*\(|\bhttp\.HandleFunc\s*\(|\bbeat_schedule\b|"
                                    r"\bcron\.schedule\s*\(|\$schedule->")
_SUBROUTER_CREATION = re.compile(r"(?:express\.Router\s*\(|\bRouter\s*\(\s*\)|APIRouter\s*\(|Blueprint\s*\(|"
                                 r"new\s+Hono\s*\(|\bgroup\s*\()")
_ENTRY_FILE = re.compile(
    r"(?:^|/)(?:main|app|wsgi|asgi|manage|server|index|cli|worker|celery|tasks|urls|routes|kernel|console|"
    r"application|bootstrap|middleware|instrumentation)\.(?:py|js|mjs|cjs|ts|go|php|rb|java|kt)$|"
    r"(?:^|/)routes/[^/]+\.(?:php|rb)$|(?:^|/)app/Providers/\w+\.php$|(?:^|/)config/routes\.rb$|(?:^|/)cmd/[^/]+/main\.go$")
# Next.js: files the framework itself loads, relative to a Next app root ("", "src/", "apps/web/" ...).
_NEXT_FILE = re.compile(r"^(?:src/)?(?:app/(?P<seg>(?:[^/]+/)*)(?:page|route|layout|loading|error|not-found|template|"
                        r"default|global-error)\.(?:tsx|jsx|ts|js)|pages/(?!_)(?P<pseg>.+)\.(?:tsx|jsx|ts|js)|"
                        r"(?:middleware|instrumentation)\.(?:ts|js))$")
# FastAPI/Flask sub-routers: handlers decorated on them are live only once the router is mounted.
_SUBROUTER_VAR = re.compile(r"^\s*(\w+)\s*=\s*(?:fastapi\.)?(?:APIRouter|Blueprint)\s*\(", re.MULTILINE)
_MOUNT_CALL = re.compile(r"\b(?:include_router|register_blueprint)\s*\(\s*([\w.]+)")


def _next_roots(ws: Workspace) -> list[str] | None:
    """Directories holding a package.json that depends on `next`; None when no manifest says (then any
    app/ or pages/ directory is taken as a Next root, as before)."""
    roots = [posixpath.dirname(p) for p, fv in ws.files.items()
             if posixpath.basename(p) == "package.json" and re.search(r'"next"\s*:', fv.text)]
    return roots or None


def next_entry_file(path: str, roots: list[str] | None) -> bool:
    if roots is None:
        rel_candidates = [path[m.start():] for m in re.finditer(r"(?:^|(?<=/))(?:src/)?(?:app|pages)/", path)] + \
            ([path] if re.match(r"^(?:src/)?(?:middleware|instrumentation)\.", path) else [])
    else:
        rel_candidates = [path[len(r) + 1:] if r else path for r in roots if not r or path.startswith(r + "/")]
    for rel in rel_candidates:
        m = _NEXT_FILE.match(rel)
        if not m:
            continue
        segs = [x for x in (m.group("seg") or m.group("pseg") or "").split("/") if x]
        if any(x.startswith("_") for x in segs):     # private folders (`_components/`) are never routed
            continue
        return True
    return False


# A file that creates the application object is where the running app starts.
_APP_CREATION = re.compile(r"^\s*\w+\s*=\s*(?:flask\.)?Flask\s*\(|^\s*\w+\s*=\s*(?:fastapi\.)?FastAPI\s*\(|"
                           r"^\s*(?:const|let|var)\s+\w+\s*=\s*express\s*\(\s*\)|^\s*\w+\s*=\s*Starlette\s*\(", re.MULTILINE)
_WORD = re.compile(r"\w+")
_MAIN_GUARD = re.compile(r"if\s+__name__\s*==\s*['\"]__main__['\"]")
_DI_ONLY = re.compile(r"(?:Injectable|Service|Component|Repository|Singleton|Inject|Named|dataclass|"
                      r"dataclasses\.dataclass|attr\.s|attrs\.define|define|frozen|Data|Getter|Setter)\b")
_IMPLICIT_METHODS = frozenset({"constructor", "init", "toString", "toJSON", "equals", "hashCode", "String", "Error",
                               "ngOnInit", "ngOnDestroy", "onModuleInit", "onModuleDestroy", "componentDidMount",
                               "componentWillUnmount", "render", "dispose", "close"})
_COMMON_NAMES = frozenset({"get", "post", "put", "patch", "delete", "index", "show", "create", "update", "store",
                           "destroy", "edit", "list", "run", "handle", "call", "execute", "process", "init", "save",
                           "load", "render", "main", "default", "apply", "check", "validate", "build", "send"})


@dataclass
class Reach:
    state: str
    path: list[str] = field(default_factory=list)       # hops from an entry point, for disclosure
    test_refs: list[str] = field(default_factory=list)
    detail: str = ""


@dataclass
class ReachabilityResult:
    by_symbol: dict[str, Reach]
    entry_symbols: set[str]
    root_files: set[str]
    precision: str                                       # exact | heuristic


def _registration_lines(ws: Workspace) -> dict[str, list[tuple[int, str]]]:
    out: dict[str, list[tuple[int, str]]] = {}
    for fv in ws.by_role("source"):
        for i, ln in enumerate(fv.lines, start=1):
            if is_comment_line(ln):
                continue
            code = strip_comment(ln, fv.language)
            if _REGISTRATION_RE.search(code):
                out.setdefault(fv.path, []).append((i, code))
    return out


def _resolve_import(spec: str, from_path: str, paths: set[str]) -> str | None:
    """Memoised per path set: the answer depends only on the spec and, when relative, the importing directory."""
    if not spec:
        return None
    memo = _memo_for(paths)
    # Non-relative imports resolve per package: `@/lib/api` means a different file in each app of a monorepo.
    key = (spec, posixpath.dirname(from_path) if spec.startswith(".") else package_of(from_path, package_roots(paths)))
    if key not in memo:
        memo[key] = _resolve_import_uncached(spec, from_path, paths)
    return memo[key]


_RESOLVE_CACHE: list[tuple[set[str], dict[tuple[str, str], str | None]]] = []


def _memo_for(paths: set[str]) -> dict[tuple[str, str], str | None]:
    for known, cached in _RESOLVE_CACHE:
        if known is paths:
            return cached
    fresh: dict[tuple[str, str], str | None] = {}
    _RESOLVE_CACHE.insert(0, (paths, fresh))
    del _RESOLVE_CACHE[4:]
    return fresh


def _resolve_import_uncached(spec: str, from_path: str, paths: set[str]) -> str | None:
    roots = package_roots(paths)
    monorepo = is_monorepo(roots)
    root = package_of(from_path, roots) if monorepo else ""
    cands: list[str] = []
    if spec.startswith("."):
        if "/" in spec:          # JS relative
            base = posixpath.normpath(posixpath.join(posixpath.dirname(from_path), spec))
        else:                    # python relative: from .x import y
            dots = len(spec) - len(spec.lstrip("."))
            base_dir = posixpath.dirname(from_path)
            for _ in range(dots - 1):
                base_dir = posixpath.dirname(base_dir)
            base = posixpath.join(base_dir, spec.lstrip(".").replace(".", "/"))
        cands += [base, base.rsplit("/", 1)[0]]
    elif spec.startswith(("@/", "~/")):
        if root:     # the alias is relative to the importing package
            cands += [f"{root}/{spec[2:]}", f"{root}/src/{spec[2:]}"]
        cands += [spec[2:], "src/" + spec[2:]]
    else:
        mod = spec.replace("\\", "/").replace(".", "/") if "/" not in spec else spec
        cands += [mod, mod.rsplit("/", 1)[0] if "/" in mod else mod]
    exts = ["", ".py", "/__init__.py", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js", ".php", ".rb", ".go"]
    suffixes = _suffix_index(paths)
    for c in cands:
        for e in exts:
            p = c + e
            if p in paths:
                return p
            hits = suffixes.get(p) if e else None
            if not hits:
                continue
            if not monorepo:
                return hits[0]
            # Monorepo: a file in the importer's own package first; another package's file only when it is the
            # only one in the repository (several packages defining it is ambiguous, not "the shortest").
            own = [h for h in hits if package_of(h, roots) == root]
            if own:
                return own[0]
            if len(hits) == 1:
                return hits[0]
    return None


_SUFFIX_CACHE: list[tuple[set[str], dict[str, list[str]]]] = []


def _suffix_index(paths: set[str]) -> dict[str, list[str]]:
    """Proper path suffix ("b/c.py" for "a/b/c.py") -> paths ending with it (shortest, then alphabetical).

    Built once per path set: resolving each import by scanning every path made whole-repository analysis
    quadratic (53 s for 1,000 files; scripts/perf_v3.py)."""
    for known, cached in _SUFFIX_CACHE:
        if known is paths:
            return cached
    index: dict[str, list[str]] = {}
    for q in sorted(paths, key=lambda x: (len(x), x)):
        segs = q.split("/")
        for k in range(1, len(segs)):
            index.setdefault("/".join(segs[k:]), []).append(q)
    _SUFFIX_CACHE.append((paths, index))
    del _SUFFIX_CACHE[:-4]
    return index


class CallResolver:
    """Which definitions a name used in a given file can mean.

    Name-only matching links a call to every same-named definition in the repository, so a live call to one
    `send_invoice` would make an unrelated, dead `send_invoice` elsewhere look reachable, and a test calling it
    would be credited for both. Resolution order: the caller's own file; an explicit import (followed through
    re-exports such as index.ts and __init__.py); definitions in files the caller imports; for Go, the caller's
    package directory; and, in languages with explicit module imports (Python, JS/TS), nothing else for top-level
    functions, which cannot be called without an import. Whatever is still matched only by name is marked
    ambiguous when more than one definition remains. Ambiguous links are never used as proof: a target reached
    only through them is `unknown`, and a test linked only through them does not count as exercising it.

    Method calls whose receiver type the index inferred (`Symbol.receiver_types`: constructor assignments,
    annotations, injected constructor parameters, `self`/`this` and their typed attributes) resolve to the nearest
    definition along that class's base chain. Overrides in subclasses are added as ambiguous links (dispatch may
    reach them, so they are possible but not proven), and a receiver whose class defines no such method anywhere
    in the repository (a library type) yields only ambiguous links. If any use of the name has an unknown
    receiver, name-only matching applies as before.
    """

    def __init__(self, ws: Workspace, idx: CodeIndex, candidates: list[Symbol]) -> None:
        self.idx = idx
        self.paths = set(ws.files)
        self.by_name: dict[str, list[Symbol]] = {}
        for c in candidates:
            self.by_name.setdefault(c.name, []).append(c)
        # Nuxt auto-imports: exported top-level functions in composables/ and utils/ resolve by name, unimported,
        # anywhere in the same Nuxt app.
        self.nuxt_roots = _nuxt_roots(ws)
        self.auto: dict[str, str] = {}
        for c in candidates:
            hit = nuxt_rel(c.path, self.nuxt_roots) if self.nuxt_roots and not c.parent and c.exported else None
            if hit and _NUXT_AUTO.match(hit[1]):
                self.auto[c.key] = hit[0]
        self.bases: dict[str, set[str]] = {}
        self.children: dict[str, set[str]] = {}
        for s in idx.all_symbols():
            if s.kind == "class" and not s.is_test:
                self.bases.setdefault(s.name, set()).update(s.bases)
                for b in s.bases:
                    self.children.setdefault(b, set()).add(s.name)
        self.file_imports: dict[str, set[str]] = {}
        roots = package_roots(self.paths)
        escaping: set[str] = set()
        for path, fi in idx.files.items():
            tgt = set()
            for spec in fi.imports.values():
                r = _resolve_import(spec, path, self.paths)
                if r and r != path:
                    tgt.add(r)
                elif r is None and spec.startswith(".") and "/" in spec and is_monorepo(roots):
                    here = package_of(path, roots)
                    dest = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
                    if here and not dest.startswith(here + "/"):
                        escaping.add(path)    # reaches outside its package into something we cannot see
            self.file_imports[path] = tgt
        self.packages: PackageGraph = build_graph(
            {p: fv.text for p, fv in ws.files.items() if fv.role == "manifest"}, self.paths, self.file_imports,
            escaping)

    def _narrow(self, path: str, cands: list[Symbol]) -> tuple[list[Symbol], bool]:
        """Candidates in packages `path` can use (see packages.py), and whether all must be treated as ambiguous.
        Never empties the set: when no candidate is visible, all are kept and all are ambiguous."""
        visible = self.packages.visible_from(path)
        if visible is None:
            return cands, False
        kept = [b for b in cands if self.packages.of(b.path) in visible]
        return (kept, False) if kept else (cands, True)

    def via_import(self, name: str, path: str, depth: int = 0) -> str | None:
        """File that defines `name` as imported into `path`, following re-exports."""
        fi = self.idx.files.get(path)
        spec = fi.imports.get(name) if fi else None
        target = _resolve_import(spec, path, self.paths) if spec else None
        if target is None or depth > 3 or target not in self.idx.files:
            return target
        if any(s.name == name for s in self.idx.files[target].symbols):
            return target
        return self.via_import(name, target, depth + 1) or target

    def _descendants(self, cls: str) -> set[str]:
        out: set[str] = set()
        frontier = [cls]
        while frontier:
            nxt = [c for f in frontier for c in self.children.get(f, ()) if c not in out and c != cls]
            out.update(nxt)
            frontier = nxt
        return out

    def _typed(self, name: str, path: str, ctx: Symbol | None, refs: set[str],
               types: set[str]) -> list[tuple[Symbol, bool]]:
        methods = [b for b in self.by_name.get(name, []) if b.parent and not (ctx is not None and b.key == ctx.key)]
        found: dict[str, tuple[Symbol, bool]] = {}

        def add(sym: Symbol, amb: bool) -> None:
            if sym.key not in found or found[sym.key][1]:
                found[sym.key] = (sym, amb)

        unresolved = False
        for cls in types - {UNTYPED, FUNCTION_REF}:
            seen: set[str] = set()
            frontier: list[str] = [cls]
            direct: list[Symbol] = []
            while frontier and not direct:          # nearest definition along the base chain
                direct = [b for b in methods if b.parent in frontier]
                seen.update(frontier)
                frontier = [p for c in frontier for p in self.bases.get(c, ()) if p not in seen]
            if direct:
                near = [b for b in direct if b.path == path] or \
                    [b for b in direct if b.path in self.file_imports.get(path, set())]
                forced = False
                if not near:
                    near, forced = self._narrow(path, direct)
                for b in near:
                    add(b, forced or len({(x.path, x.parent) for x in near}) > 1)
            overrides = [b for b in methods if b.parent in self._descendants(cls)]
            for b in overrides:
                add(b, True)
            unresolved = unresolved or not (direct or overrides)
        if unresolved:    # e.g. a library type: no repository definition is known to be the target
            for b in methods:
                add(b, True)
        if FUNCTION_REF in types:
            for b, amb in self._by_name(name, path, ctx, refs):
                if not b.parent:
                    add(b, amb)
        return list(found.values())

    def resolve(self, name: str, path: str, ctx: Symbol | None = None,
                refs: set[str] | None = None) -> list[tuple[Symbol, bool]]:
        refs = refs or set()
        types = ctx.receiver_types.get(name) if ctx is not None else None
        if types and UNTYPED not in types and types - {FUNCTION_REF}:
            return self._typed(name, path, ctx, refs, types)
        return self._by_name(name, path, ctx, refs)

    def _by_name(self, name: str, path: str, ctx: Symbol | None, refs: set[str]) -> list[tuple[Symbol, bool]]:
        imported_files = self.file_imports.get(path, set())
        fi = self.idx.files.get(path)
        lang = fi.language if fi else None
        explicit_imports = lang in ("python", "javascript", "typescript")
        caller_imports = fi.imports if fi else {}
        cands = [b for b in self.by_name.get(name, []) if not (ctx is not None and b.key == ctx.key)]
        cands = [b for b in cands if not (b.parent and b.name in _COMMON_NAMES and not (
            (ctx and ctx.parent == b.parent) or b.parent in refs or b.path in imported_files))]
        if not cands:
            return []
        local = [b for b in cands if b.path == path]
        if local:
            return [(b, False) for b in local]
        if name in caller_imports:
            target = self.via_import(name, path)
            hit = [b for b in cands if b.path == target] if target else []
            if hit:
                return [(b, False) for b in hit]
            if target is None and explicit_imports and not caller_imports[name].startswith((".", "@/", "~/")):
                return []    # imported from a package outside the repository: not these definitions
            near, forced = self._narrow(path, cands)
            return [(b, forced or len({c.path for c in near}) > 1) for b in near]
        in_imported = [b for b in cands if b.path in imported_files]
        if in_imported:
            return [(b, len({c.path for c in in_imported}) > 1) for b in in_imported]
        if self.auto:
            here = nuxt_rel(path, self.nuxt_roots)
            auto = [b for b in cands if here and self.auto.get(b.key) == here[0]]
            if auto:
                return [(b, len({c.path for c in auto}) > 1) for b in auto]
        if lang == "go":   # same package = same directory, no import needed
            same_pkg = [b for b in cands if posixpath.dirname(b.path) == posixpath.dirname(path)]
            if same_pkg:
                return [(b, False) for b in same_pkg]
        if explicit_imports:
            cands = [b for b in cands if b.parent]     # methods: receiver type unknown, so matched by name only
        near, forced = self._narrow(path, cands)
        return [(b, forced or len({(c.path, c.parent) for c in near}) > 1) for b in near]


# --- Nuxt -----------------------------------------------------------------------------------------------------------
_NUXT_ENTRY = re.compile(r"^(?:app/)?(?:app|error)\.vue$|^(?:app/)?(?:pages|layouts|middleware|plugins)/.+\.(?:vue|ts|js|mjs)$|"
                         r"^server/(?:api|routes|middleware|plugins)/.+\.(?:ts|js|mjs)$")
_NUXT_AUTO = re.compile(r"^(?:app/)?(?:composables|utils)/(?:[^/]+|[^/]+/index)\.(?:ts|js|mjs)$|"
                        r"^server/utils/[^/]+\.(?:ts|js|mjs)$")
_NUXT_COMPONENT = re.compile(r"^(?:app/)?components/(.+)\.vue$")
_TAG = re.compile(r"<\s*([A-Z][\w]*|[a-z][a-z0-9]*(?:-[a-z0-9]+)+)\b")


def _nuxt_roots(ws: Workspace) -> list[str]:
    return [posixpath.dirname(p) for p, fv in ws.files.items()
            if posixpath.basename(p) == "package.json" and re.search(r'"nuxt"\s*:', fv.text)]


def nuxt_rel(path: str, roots: list[str]) -> tuple[str, str] | None:
    for r in sorted(roots, key=len, reverse=True):
        if not r or path.startswith(r + "/"):
            return r, (path[len(r) + 1:] if r else path)
    return None


def _pascal(text: str) -> str:
    return "".join(w[:1].upper() + w[1:] for w in re.split(r"[-_/.]", text) if w)


def _nuxt_component_name(rel_inside: str) -> str:
    """components/cart/CartSummary.vue -> CartSummary (Nuxt drops a prefix the file name repeats)."""
    parts = [_pascal(p) for p in rel_inside.split("/") if p]
    if parts and parts[-1] == "Index":
        parts = parts[:-1]
    name = ""
    for p in parts:
        name = p if p.startswith(name) and name else name + p
    return name


def _nuxt(ws: Workspace) -> tuple[set[str], dict[str, set[str]]]:
    """Files Nuxt loads itself, and component-tag edges (file -> component file)."""
    roots = _nuxt_roots(ws)
    if not roots:
        return set(), {}
    entry: set[str] = set()
    components: dict[tuple[str, str], str] = {}
    for p, fv in ws.files.items():
        if fv.role != "source" or not (hit := nuxt_rel(p, roots)):
            continue
        root, rel = hit
        if _NUXT_ENTRY.match(rel):
            entry.add(p)
        m = _NUXT_COMPONENT.match(rel)
        if m:
            name = _nuxt_component_name(m.group(1))
            components[(root, name)] = p
            components[(root, "Lazy" + name)] = p
    edges: dict[str, set[str]] = {}
    for p, fv in ws.files.items():
        if fv.role != "source" or not p.endswith(".vue") or not (hit := nuxt_rel(p, roots)):
            continue
        for tag in set(_TAG.findall(fv.text)):
            target = components.get((hit[0], _pascal(tag)))
            if target and target != p:
                edges.setdefault(p, set()).add(target)
    return entry, edges


# --- Spring ---------------------------------------------------------------------------------------------------------
_SPRING_APP = re.compile(r"@SpringBootApplication\b(?:\s*\(([^)]*)\))?")
_COMPONENT_SCAN = re.compile(r"@ComponentScan\s*\(([^)]*)\)")
_JAVA_PACKAGE = re.compile(r"^\s*package\s+([\w.]+)", re.MULTILINE)


def _spring_scan_packages(ws: Workspace) -> list[str]:
    """Packages Spring's component scan covers; [] when unknown (then annotations count everywhere)."""
    if not ws.snapshot_complete:
        return []
    out: list[str] = []
    for fv in ws.by_role("source"):
        if fv.language not in ("java", "kotlin"):
            continue
        app = _SPRING_APP.search(fv.text)
        scans = [m.group(1) for m in _COMPONENT_SCAN.finditer(fv.text)]
        if not app and not scans:
            continue
        explicit = re.findall(r"['\"]([\w.]+)['\"]", " ".join(scans + [app.group(1) or "" if app else ""]))
        pkg = _JAVA_PACKAGE.search(fv.text)
        out += explicit or ([pkg.group(1)] if pkg and app else [])
    return out


def _outside_scan(fv, packages: list[str]) -> bool:
    if not packages or fv.language not in ("java", "kotlin"):
        return False
    m = _JAVA_PACKAGE.search(fv.text)
    pkg = m.group(1) if m else ""
    return not any(pkg == b or pkg.startswith(b + ".") for b in packages)


# --- Django ---------------------------------------------------------------------------------------------------------
_DJ_SETTINGS = re.compile(r"^\s*(?:INSTALLED_APPS|ROOT_URLCONF)\s*[:=]", re.MULTILINE)
_DJ_ROOT_URLCONF = re.compile(r"^\s*ROOT_URLCONF\s*=\s*['\"]([\w.]+)['\"]", re.MULTILINE)
_DJ_DOTTED = re.compile(r"['\"]([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)['\"]")
_DJ_INCLUDE = re.compile(r"\binclude\s*\(\s*\(?\s*['\"]([\w.]+)['\"]")
_DJ_COMMAND = re.compile(r"(?:^|/)management/commands/(?!_)[^/]+\.py$")
_DJ_AUTOLOADED = ("apps.py", "models.py", "admin.py", "__init__.py")


@dataclass
class _Django:
    """What Django itself loads (ADR-0008 framework rules). Only applied to a complete repository view."""

    active: bool = False
    roots: set[str] = field(default_factory=set)             # modules Django imports itself
    symbols: set[tuple[str, str]] = field(default_factory=set)   # (path, name) named by dotted settings strings
    urlconfs: set[str] = field(default_factory=set)          # ROOT_URLCONF modules
    includes: dict[str, set[str]] = field(default_factory=dict)  # module -> modules it include()s


def _dotted(dotted: str, paths: set[str]) -> tuple[str | None, str | None]:
    """'shop.middleware.Audit' -> (path of shop/middleware.py, 'Audit'); 'shop.urls' -> (shop/urls.py, None)."""
    def module(parts: list[str]) -> str | None:
        rel = "/".join(parts)
        for cand in (rel + ".py", rel + "/__init__.py"):
            hit = [p for p in paths if p == cand or p.endswith("/" + cand)]
            if len(hit) == 1:
                return hit[0]
        return None
    parts = dotted.split(".")
    m = module(parts)
    if m:
        return m, None
    m = module(parts[:-1]) if len(parts) > 1 else None
    return (m, parts[-1]) if m else (None, None)


def _django(ws: Workspace) -> _Django:
    dj = _Django()
    settings = [fv for fv in ws.by_role("source") if fv.language == "python" and _DJ_SETTINGS.search(fv.text)]
    if not settings or not ws.snapshot_complete:
        return dj
    paths = {p for p, fv in ws.files.items() if fv.role == "source"}
    for fv in settings:
        dj.roots.add(fv.path)
        for m in _DJ_ROOT_URLCONF.finditer(fv.text):
            mod, _ = _dotted(m.group(1), paths)
            if mod:
                dj.urlconfs.add(mod)
        for dotted in _DJ_DOTTED.findall(fv.text):
            mod, name = _dotted(dotted, paths)
            if mod:
                dj.roots.add(mod)
                if name:
                    dj.symbols.add((mod, name))
            # an installed app: Django imports its AppConfig, models and admin modules itself
            pkg, _ = _dotted(dotted.split(".apps.")[0], paths)
            if pkg and pkg.endswith("/__init__.py"):
                base = pkg[: -len("__init__.py")]
                dj.roots.update(p for p in paths if p.startswith(base) and p[len(base):] in _DJ_AUTOLOADED)
    for p in paths:
        if _DJ_COMMAND.search(p):
            dj.roots.add(p)
            dj.symbols.add((p, "Command"))
        for inc in _DJ_INCLUDE.findall(ws.files[p].text):
            mod, _ = _dotted(inc, paths)
            if mod:
                dj.includes.setdefault(p, set()).add(mod)
    dj.active = bool(dj.urlconfs)
    return dj


def analyse_reachability(ws: Workspace, idx: CodeIndex, targets: list[Symbol]) -> ReachabilityResult:
    prod_syms = [s for s in idx.all_symbols() if not s.is_test and ws.files[s.path].role == "source"]
    reg_lines = _registration_lines(ws)
    paths = set(ws.files)

    # --- entry symbols ---------------------------------------------------------
    entry: set[str] = set()
    next_roots = _next_roots(ws)
    subrouters = {p: set(_SUBROUTER_VAR.findall(fv.text)) for p, fv in ws.files.items()
                  if fv.role == "source" and _SUBROUTER_VAR.search(fv.text)}
    on_subrouter: dict[str, set[str]] = {}     # sub-router file -> handler keys decorated on its router
    dj = _django(ws)
    nuxt_entry, nuxt_edges = _nuxt(ws)
    scan_packages = _spring_scan_packages(ws)
    conditional: set[tuple[str, str]] = set()   # (path, key) registered on a sub-router: live only if that module is reachable
    for s in prod_syms:
        if _outside_scan(ws.files[s.path], scan_packages):
            pass   # Spring never instantiates a component outside its scanned packages: annotations do nothing
        elif any(_ENTRY_DECORATOR.search(d.lstrip("@")) or _ENTRY_DECORATOR.search(d) for d in s.decorators):
            objs = {d.lstrip("@").split(".", 1)[0] for d in s.decorators}
            if objs & subrouters.get(s.path, set()):
                on_subrouter.setdefault(s.path, set()).add(s.key)
            elif dj.active and any(d.lstrip("@").startswith("receiver(") for d in s.decorators):
                conditional.add((s.path, s.key))     # a signal receiver connects only when its module is imported
            else:
                entry.add(s.key)
        if (s.path, s.name) in dj.symbols:
            entry.add(s.key)
        if next_entry_file(s.path, next_roots) and s.exported:
            entry.add(s.key)
    # Django: a URLconf other than ROOT_URLCONF is live only through include(); treat it like a sub-router.
    dj_sub_urls = {p for p in paths if dj.active and posixpath.basename(p) == "urls.py" and p not in dj.urlconfs}
    reg_roots = {p for p in reg_lines if not _SUBROUTER_CREATION.search(ws.files[p].text)
                 and _APP_ROOT_REGISTRATION.search(ws.files[p].text) and p not in dj_sub_urls}
    syms_named: dict[str, list[Symbol]] = {}
    for s in prod_syms:
        syms_named.setdefault(s.name, []).append(s)
    for path, lines in reg_lines.items():
        sub = bool(_SUBROUTER_CREATION.search(ws.files[path].text)) or path in dj_sub_urls
        for _, code in lines:
            idents = set(IDENT_RE.findall(code)) | set(re.findall(r"['\"]([A-Za-z_]\w*)['\"]", code)) | \
                set(re.findall(r"['\"]\w+@(\w+)['\"]", code)) | set(re.findall(r"#(\w+)['\"]", code))
            for s in (x for n in sorted(idents) for x in syms_named.get(n, [])):
                if s.kind != "class":
                    if s.parent and s.name in _COMMON_NAMES and s.parent not in code:
                        continue
                    if sub or not (_ENTRY_FILE.search(path) or path in reg_roots):
                        conditional.add((path, s.key))
                    else:
                        entry.add(s.key)
    for fv in ws.by_role("source"):
        if _MAIN_GUARD.search(fv.text):
            after = fv.text[_MAIN_GUARD.search(fv.text).end():]  # type: ignore[union-attr]
            for s in prod_syms:
                if s.path == fv.path and re.search(rf"\b{re.escape(s.name)}\s*\(", after):
                    entry.add(s.key)

    # --- root modules ------------------------------------------------------------
    roots: set[str] = set()
    for fv in ws.by_role("source"):
        sub = bool(_SUBROUTER_CREATION.search(fv.text))
        if _MAIN_GUARD.search(fv.text) or next_entry_file(fv.path, next_roots) or _APP_CREATION.search(fv.text) or (_ENTRY_FILE.search(fv.path) and not sub and fv.path not in dj_sub_urls) or fv.path in reg_roots:
            roots.add(fv.path)
    roots |= dj.roots | nuxt_entry

    # --- graph ----------------------------------------------------------------------
    by_name: dict[str, list[Symbol]] = {}
    for s in prod_syms:
        by_name.setdefault(s.name, []).append(s)
    file_imports: dict[str, set[str]] = {}
    for path, fi in idx.files.items():
        if ws.files[path].role != "source":
            continue
        tgt = set()
        for spec in fi.imports.values():
            r = _resolve_import(spec, path, paths)
            if r and r != path:
                tgt.add(r)
        file_imports[path] = tgt

    resolver = CallResolver(ws, idx, prod_syms)

    # A sub-router's handlers become live from the file that mounts it (include_router / register_blueprint),
    # once that file is reachable. Importing the module without mounting the router does not count.
    mounted_by: dict[str, set[str]] = {}
    for path, fv in ws.files.items():
        if fv.role != "source" or path not in idx.files:
            continue
        for target in _MOUNT_CALL.findall(fv.text):
            head, _, rest = target.partition(".")
            mount_spec = idx.files[path].imports.get(head)
            src: str | None
            if mount_spec is None and head in subrouters.get(path, set()):
                src = path
            else:
                src = _resolve_import(mount_spec, path, paths) if mount_spec else None
                if mount_spec and src and src not in subrouters and rest:  # `from app import routers` → routers.items.router
                    src = _resolve_import(mount_spec + "." + rest.split(".")[0], path, paths) or src
            if src in on_subrouter:
                mounted_by.setdefault(path, set()).update(on_subrouter[src])

    def edges_from_refs(refs: set[str], ctx: Symbol | None, path: str) -> list[tuple[str, bool]]:
        return [(sym.key, amb) for name in sorted(refs) for sym, amb in resolver.resolve(name, path, ctx, refs)]

    sym_by_key = {s.key: s for s in prod_syms}
    by_path: dict[str, list[Symbol]] = {}
    members: dict[tuple[str, str], list[Symbol]] = {}
    for s in prod_syms:
        by_path.setdefault(s.path, []).append(s)
        if s.parent:
            members.setdefault((s.path, s.parent), []).append(s)
    cond_by_path: dict[str, list[str]] = {}
    for p, k in conditional:
        cond_by_path.setdefault(p, []).append(k)
    adj: dict[str, list[tuple[str, bool]]] = {}
    for s in prod_syms:
        adj[s.key] = edges_from_refs(s.calls, s, s.path) + [(f"module:{s.path}", False)]
        if s.kind == "class":
            # A reachable class makes its methods reachable when something outside the code may call them: a
            # framework base class or dispatching decorator (views, controllers, models), or a hook/dunder name.
            # A plain repository class (a service, possibly injected) only has the methods that are called:
            # the others get an ambiguous link, so they read as `unknown`, never as proven live.
            dispatched = s.key in entry or any(not _DI_ONLY.match(d.lstrip("@")) for d in s.decorators) or \
                any(b not in resolver.bases and b != "object" for b in s.bases)
            adj[s.key] += [(m.key, not (dispatched or m.decorators or m.name.startswith("__")
                                        or m.name in _IMPLICIT_METHODS or m.name in _COMMON_NAMES))
                           for m in members.get((s.path, s.name), [])]
    for path, fi in idx.files.items():
        if ws.files[path].role != "source":
            continue
        # Module-level code runs on import; it may call/register symbols and import other modules.
        adj[f"module:{path}"] = edges_from_refs(fi.module_refs, None, path) + \
            [(f"module:{p}", False) for p in
             sorted(file_imports.get(path, set()) | dj.includes.get(path, set()) | nuxt_edges.get(path, set()))]
        # A reachable route module makes its decorated/registered handlers reachable.
        adj[f"module:{path}"] += [(s.key, False) for s in by_path.get(path, []) if s.key in entry]
        adj[f"module:{path}"] += [(k, False) for k in sorted(cond_by_path.get(path, []))]
        adj[f"module:{path}"] += [(k, False) for k in sorted(mounted_by.get(path, set()))]

    # Symbols reachable from roots/entries: first through resolved edges only, then through any edge.
    # Every set is walked in sorted order: the first path found is the one cited, and it must not depend on the process.
    start = [f"module:{r}" for r in sorted(roots) if f"module:{r}" in adj] + sorted(entry)

    def bfs(allow_ambiguous: bool) -> dict[str, str | None]:
        seen: dict[str, str | None] = {n: None for n in start}
        q = deque(start)
        while q:
            n = q.popleft()
            for m, amb in adj.get(n, []):
                if (allow_ambiguous or not amb) and m not in seen:
                    seen[m] = n
                    q.append(m)
        return seen
    parent = bfs(False)
    parent_any = bfs(True)

    def hops(n: str) -> list[str]:
        out: list[str] = []
        cur: str | None = n
        while cur is not None and len(out) < 12:
            sym = sym_by_key.get(cur)
            out.append(f"{sym.path}:{sym.start} {sym.name}" if sym else cur)
            cur = parent.get(cur)
        return list(reversed(out))

    # `\bname\b` matches exactly when `name` is one of the text's maximal \w+ runs, so each test file is scanned once
    # instead of once per changed symbol. Names that are not plain words keep the regular expression.
    test_corpus: dict[str, str] = {fv.path: fv.text for fv in ws.files.values() if fv.role == "test"}
    test_words = {p: set(_WORD.findall(txt)) for p, txt in test_corpus.items()} if targets else {}

    def test_refs(name: str) -> list[str]:
        if _WORD.fullmatch(name):
            return [p for p, words in test_words.items() if name in words]
        pattern = re.compile(rf"\b{re.escape(name)}\b")
        return [p for p, txt in test_corpus.items() if pattern.search(txt)]
    precision = "exact" if all(fi.precision == "exact" for fi in idx.files.values()) else "heuristic"
    res: dict[str, Reach] = {}
    for t in targets:
        trefs = test_refs(t.name)
        if t.kind == "module":
            node = f"module:{t.path}"
            if t.path in roots or node in parent:
                res[t.key] = Reach(REACH_REACHABLE, hops(node), trefs, "module is loaded by a production entry point")
            elif not ws.snapshot_complete:
                res[t.key] = Reach(REACH_UNKNOWN, [], trefs, "no production module imports this file in the supplied files")
            else:
                res[t.key] = Reach(REACH_UNREFERENCED, [], trefs, "no production module imports this file")
        elif t.key in entry:
            res[t.key] = Reach(REACH_ENTRYPOINT, hops(t.key), trefs, "registered production entry point")
        elif t.key in parent:
            res[t.key] = Reach(REACH_REACHABLE, hops(t.key), trefs, "reachable from a production entry point")
        elif t.key in parent_any:
            res[t.key] = Reach(REACH_UNKNOWN, [], trefs,
                               f"reached only through a call to the name '{t.name}', which more than one definition "
                               "shares; which one runs could not be resolved")
        elif not ws.snapshot_complete:
            res[t.key] = Reach(REACH_UNKNOWN, [], trefs,
                               "no production caller or registration found in the supplied files, and the repository "
                               "snapshot is incomplete")
        elif trefs:
            res[t.key] = Reach(REACH_TEST_ONLY, [], trefs, "referenced only from tests")
        else:
            res[t.key] = Reach(REACH_UNREFERENCED, [], [], "not referenced or registered anywhere in the repository")
    return ReachabilityResult(by_symbol=res, entry_symbols=entry, root_files=roots, precision=precision)


# --- string-keyed dispatch ----------------------------------------------------------
# A registration that binds a string key to a handler (Gate::define('delete-page', [Policy::class, 'delete']),
# emitter.on('order.paid', onPaid), Event::listen('x', H::class)). Code that passes the same key as a literal
# (authorize('delete-page'), emit('order.paid')) dispatches to that handler.
_KEYED_REGISTRATION = re.compile(
    r"(?:Gate::define|Event::listen|\bon|addListener|subscribe|register\w*|listen|command|handle)\s*\(\s*"
    r"['\"]([\w:.\-/]{3,})['\"]\s*,(.*)$")
_CLASS_METHOD = re.compile(r"\[\s*\\?([\w\\]+)::class\s*,\s*['\"](\w+)['\"]\s*\]|['\"]([\w\\]+)@(\w+)['\"]")


def keyed_dispatch(ws: Workspace, idx: CodeIndex) -> dict[str, list[Symbol]]:
    """dispatch key -> production handler symbols registered for it."""
    prod = [s for s in idx.all_symbols() if not s.is_test]
    classes = {(s.path, s.name) for s in prod if s.kind == "class"}
    out: dict[str, list[Symbol]] = {}
    for fv in ws.by_role("source"):
        for ln in fv.lines:
            code = strip_comment(ln, fv.language)
            m = _KEYED_REGISTRATION.search(code)
            if not m:
                continue
            key, rest = m.group(1), m.group(2)
            handlers: list[Symbol] = []
            for cm in _CLASS_METHOD.finditer(rest):
                cls = (cm.group(1) or cm.group(3)).rsplit("\\", 1)[-1]
                meth = cm.group(2) or cm.group(4)
                handlers += [s for s in prod if s.name == meth and (s.path, cls) in classes]
            if not handlers:
                names = set(IDENT_RE.findall(rest)) - _COMMON_NAMES
                handlers = [s for s in prod if s.name in names and s.kind != "module"]
            if handlers:
                out.setdefault(key, []).extend(handlers)
    return out


def dispatch_targets(sym: Symbol, keyed: dict[str, list[Symbol]]) -> list[Symbol]:
    """Handlers `sym` dispatches to by passing a registered key as a string literal in a call."""
    out: list[Symbol] = []
    for key, handlers in keyed.items():
        if re.search(r"\(\s*['\"]" + re.escape(key) + r"['\"]", sym.body):
            out.extend(h for h in handlers if h.key != sym.key)
    return out
