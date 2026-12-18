"""Monorepo package boundaries.

A package is a directory holding a build manifest (package.json, pyproject.toml, setup.py, go.mod, composer.json,
Cargo.toml, pom.xml, build.gradle, Gemfile). Each file belongs to its innermost package.

Two uses:
- Import resolution prefers the caller's own package: `@/lib/api` in apps/admin means apps/admin/src/lib/api, not
  a same-named file in apps/web (on this repository, 170 of 3,532 imports had resolved into the wrong app).
- Name-only call matching may narrow its candidates to the packages a caller can actually use: its own package,
  the packages its manifest declares as dependencies (transitively), and packages its files import by path.
  Narrowing is applied only when the caller's package is "sealed": its manifest's dependencies could be read
  (package.json, pyproject.toml, go.mod, composer.json) and none of its relative imports escapes the package into
  a file the snapshot cannot resolve. Otherwise nothing is narrowed. Narrowing never empties a candidate set
  (see CallResolver): if no candidate is visible, all stay and all are ambiguous.
"""
from __future__ import annotations

import json
import posixpath
import re
import tomllib
from dataclasses import dataclass, field

_MANIFEST = re.compile(r"(?:^|/)(package\.json|pyproject\.toml|setup\.py|go\.mod|composer\.json|Cargo\.toml|"
                       r"pom\.xml|build\.gradle(?:\.kts)?|Gemfile)$")
_READABLE = {"package.json", "pyproject.toml", "go.mod", "composer.json"}
_SKIP = re.compile(r"(?:^|/)(?:node_modules|vendor|\.venv|venv|site-packages|dist|build)/")

_ROOTS_CACHE: list[tuple[set[str], list[str]]] = []


def package_roots(paths: set[str] | list[str]) -> list[str]:
    """Package directories, longest first ("" is the repository root when it has a manifest)."""
    if isinstance(paths, set):
        for known, cached in _ROOTS_CACHE:
            if known is paths:
                return cached
    roots = sorted({posixpath.dirname(p) for p in paths if _MANIFEST.search(p) and not _SKIP.search(p)},
                   key=lambda r: (-len(r), r))
    if isinstance(paths, set):
        _ROOTS_CACHE.insert(0, (paths, roots))
        del _ROOTS_CACHE[4:]
    return roots


def package_of(path: str, roots: list[str]) -> str:
    for r in roots:
        if not r or path.startswith(r + "/"):
            return r
    return ""


def is_monorepo(roots: list[str]) -> bool:
    return len(roots) >= 2


_PEP508_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _read_manifest(path: str, text: str) -> tuple[str | None, set[str]] | None:
    """(package name, declared dependency names), or None when the manifest cannot be read."""
    base = posixpath.basename(path)
    try:
        if base == "package.json":
            d = json.loads(text)
            deps: set[str] = set()
            for k in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                deps |= set((d.get(k) or {}).keys())
            return d.get("name"), deps
        if base == "composer.json":
            d = json.loads(text)
            return d.get("name"), set((d.get("require") or {}).keys()) | set((d.get("require-dev") or {}).keys())
        if base == "pyproject.toml":
            d = tomllib.loads(text)
            proj = d.get("project") or {}
            poetry = (d.get("tool") or {}).get("poetry") or {}
            name = proj.get("name") or poetry.get("name")
            deps = set()
            reqs = list(proj.get("dependencies") or [])
            for group in (proj.get("optional-dependencies") or {}).values():
                reqs += list(group)
            for r in reqs:
                m = _PEP508_NAME.match(r)
                if m:
                    deps.add(_norm(m.group(1)))
            deps |= {_norm(k) for k in (poetry.get("dependencies") or {})}
            return (_norm(name) if name else None), deps
        if base == "go.mod":
            name = None
            deps = set()
            in_block = False
            for ln in text.splitlines():
                s = ln.strip()
                if s.startswith("module "):
                    name = s.split()[1]
                elif s.startswith("require ("):
                    in_block = True
                elif in_block and s == ")":
                    in_block = False
                elif s.startswith("require ") and "(" not in s:
                    deps.add(s.split()[1])
                elif in_block and s and not s.startswith("//"):
                    deps.add(s.split()[0])
            return name, deps
    except (ValueError, tomllib.TOMLDecodeError, AttributeError, TypeError, IndexError):
        return None
    return None


@dataclass
class PackageGraph:
    roots: list[str]
    names: dict[str, str] = field(default_factory=dict)          # package root -> declared name
    deps: dict[str, set[str]] = field(default_factory=dict)      # package root -> package roots it may use
    sealed: set[str] = field(default_factory=set)                # roots whose visibility is fully known

    @property
    def monorepo(self) -> bool:
        return is_monorepo(self.roots)

    def of(self, path: str) -> str:
        return package_of(path, self.roots)

    def visible_from(self, path: str) -> set[str] | None:
        """Package roots code in `path` can use, or None when that is not known (no narrowing)."""
        if not self.monorepo:
            return None
        root = self.of(path)
        if root not in self.sealed:
            return None
        out, frontier = {root}, [root]
        while frontier:
            nxt = [d for r in frontier for d in self.deps.get(r, ()) if d not in out]
            out.update(nxt)
            frontier = nxt
        return out


def build_graph(manifests: dict[str, str], paths: set[str], file_imports: dict[str, set[str]],
                escaping_unresolved: set[str]) -> PackageGraph:
    """`manifests`: manifest path -> text. `file_imports`: file -> files its imports resolved to.
    `escaping_unresolved`: files with a relative import that leaves their package and does not resolve."""
    g = PackageGraph(roots=package_roots(paths))
    declared: dict[str, set[str]] = {}
    readable: set[str] = set()
    for p, text in manifests.items():
        if _SKIP.search(p) or not _MANIFEST.search(p):
            continue
        root = posixpath.dirname(p)
        if posixpath.basename(p) not in _READABLE:
            continue
        got = _read_manifest(p, text)
        if got is None:
            continue
        name, deps = got
        readable.add(root)
        if name:
            g.names[root] = _norm(name) if posixpath.basename(p) == "pyproject.toml" else name
        declared.setdefault(root, set()).update(deps)
    by_name = {n: r for r, n in g.names.items()}
    for root, deps in declared.items():
        g.deps.setdefault(root, set()).update(by_name[d] for d in deps if d in by_name and by_name[d] != root)
    # Packages a file actually imports by path are usable from its package, declared or not.
    for src, targets in file_imports.items():
        a = g.of(src)
        for t in targets:
            b = g.of(t)
            if b != a:
                g.deps.setdefault(a, set()).add(b)
    leaky = {g.of(f) for f in escaping_unresolved}
    g.sealed = {r for r in g.roots if r in readable and r not in leaky}
    return g
