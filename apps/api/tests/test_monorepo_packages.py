"""Monorepo package boundaries: imports resolve inside the importing package, and name-only matching does not
link a call to a same-named definition in a package the caller cannot use."""
from __future__ import annotations

import json

from app.verification.v3.changes import materialise, parse_diff
from app.verification.v3.packages import build_graph, package_of, package_roots
from app.verification.v3.reachability import CallResolver, _resolve_import
from app.verification.v3.symbols import build_index
from tests.test_verification_v3 import bundle


def _pkg(name: str, deps: dict[str, str] | None = None) -> str:
    return json.dumps({"name": name, "dependencies": deps or {}})


WEB_CALLER = "export function run(x) {\n  return x.sync()\n}\n"
WEB_SYNC = "export class Syncer {\n  sync() {\n    return 1\n  }\n}\n"
ADMIN_SYNC = "export class Exporter {\n  sync() {\n    return 2\n  }\n}\n"


def _resolver(files: dict[str, str]) -> CallResolver:
    b = bundle(files, {"apps/admin/src/touch.ts": "export const t = 1\n"}, ["x"])
    ws = materialise(parse_diff(b.diff_text), b.snapshot)
    idx = build_index(ws, None)
    return CallResolver(ws, idx, [s for s in idx.all_symbols() if not s.is_test])


def _sync_targets(r: CallResolver) -> dict[str, bool]:
    return {s.path: amb for s, amb in r.resolve("sync", "apps/web/src/run.ts")}


BASE = {"apps/web/package.json": _pkg("web"), "apps/admin/package.json": _pkg("admin"),
        "apps/web/src/run.ts": WEB_CALLER, "apps/web/src/syncer.ts": WEB_SYNC,
        "apps/admin/src/exporter.ts": ADMIN_SYNC}


def test_alias_imports_resolve_inside_the_importing_package():
    paths = {"apps/web/package.json", "apps/admin/package.json", "apps/web/src/lib/api.ts",
             "apps/admin/src/lib/api.ts", "apps/admin/src/page.tsx", "apps/web/src/page.tsx"}
    assert _resolve_import("@/lib/api", "apps/admin/src/page.tsx", paths) == "apps/admin/src/lib/api.ts"
    assert _resolve_import("@/lib/api", "apps/web/src/page.tsx", paths) == "apps/web/src/lib/api.ts"


def test_a_suffix_defined_by_several_other_packages_is_not_guessed():
    paths = {"a/package.json", "b/package.json", "c/package.json", "b/src/util/x.ts", "c/src/util/x.ts",
             "a/src/main.ts"}
    assert _resolve_import("@/util/x", "a/src/main.ts", paths) is None
    one = paths - {"c/src/util/x.ts"}         # a new set: resolution caches are per path-set object
    assert _resolve_import("@/util/x", "a/src/main.ts", one) == "b/src/util/x.ts"   # unique: still found


def test_name_only_matching_stays_inside_the_callers_packages():
    assert _sync_targets(_resolver(BASE)) == {"apps/web/src/syncer.ts": False}


def test_a_declared_dependency_makes_the_other_package_visible():
    files = {**BASE, "apps/web/package.json": _pkg("web", {"admin": "workspace:*"})}
    assert _sync_targets(_resolver(files)) == {"apps/web/src/syncer.ts": True, "apps/admin/src/exporter.ts": True}


def test_an_import_escaping_the_package_unresolved_disables_narrowing():
    files = {**BASE, "apps/web/src/run.ts": "import { y } from '../../../shared/y'\n" + WEB_CALLER}
    assert _sync_targets(_resolver(files)) == {"apps/web/src/syncer.ts": True, "apps/admin/src/exporter.ts": True}


def test_an_unreadable_manifest_disables_narrowing():
    files = {**BASE, "apps/web/package.json": "{ not json"}
    assert _sync_targets(_resolver(files)) == {"apps/web/src/syncer.ts": True, "apps/admin/src/exporter.ts": True}


def test_when_no_candidate_is_visible_all_stay_and_all_are_ambiguous():
    files = {k: v for k, v in BASE.items() if k != "apps/web/src/syncer.ts"}
    assert _sync_targets(_resolver(files)) == {"apps/admin/src/exporter.ts": True}


def test_a_single_package_repository_is_unchanged():
    files = {"package.json": _pkg("one"), "src/run.ts": WEB_CALLER, "src/syncer.ts": WEB_SYNC,
             "src/exporter.ts": ADMIN_SYNC}
    b = bundle(files, {"src/touch.ts": "export const t = 1\n"}, ["x"])
    ws = materialise(parse_diff(b.diff_text), b.snapshot)
    idx = build_index(ws, None)
    r = CallResolver(ws, idx, [s for s in idx.all_symbols() if not s.is_test])
    assert {s.path: amb for s, amb in r.resolve("sync", "src/run.ts")} == \
        {"src/syncer.ts": True, "src/exporter.ts": True}


def test_package_graph_reads_python_go_and_composer_dependencies():
    manifests = {
        "svc/pyproject.toml": '[project]\nname = "svc_core"\ndependencies = ["Shared-Lib>=1", "requests"]\n',
        "shared/pyproject.toml": '[project]\nname = "shared_lib"\n',
        "go/a/go.mod": "module example.com/a\n\nrequire (\n\texample.com/b v0.0.0\n)\n",
        "go/b/go.mod": "module example.com/b\n",
        "php/app/composer.json": json.dumps({"name": "acme/app", "require": {"acme/lib": "*"}}),
        "php/lib/composer.json": json.dumps({"name": "acme/lib"}),
        "jvm/pom.xml": "<project/>",
    }
    paths = set(manifests) | {"svc/x.py", "jvm/src/A.java"}
    g = build_graph(manifests, paths, {}, set())
    assert g.deps["svc"] == {"shared"} and g.deps["go/a"] == {"go/b"} and g.deps["php/app"] == {"php/lib"}
    assert g.visible_from("svc/x.py") == {"svc", "shared"}
    assert g.visible_from("jvm/src/A.java") is None           # pom.xml dependencies are not read: no narrowing
    roots = package_roots(paths)
    assert package_of("go/a/main.go", roots) == "go/a" and package_of("README.md", roots) == ""
