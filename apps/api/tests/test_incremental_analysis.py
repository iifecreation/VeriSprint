"""Incremental indexing (content-addressed per-file index cache) and the commit-addressed snapshot store."""
from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path

import pytest

from app.verification.v3.adapter import GitHubContextProvider
from app.verification.v3.changes import materialise, parse_diff
from app.verification.v3.index_cache import DEFAULT_CACHE, IndexCache
from app.verification.v3.manifest import SnapshotManifest
from app.verification.v3.model import RepoSnapshot
from app.verification.v3.pipeline import EngineOptions, verify
from app.verification.v3.snapshot_store import SnapshotIntegrityError, SnapshotStore
from app.verification.v3.symbols import build_index
from tests.test_verification_v3 import bundle

ROOT = Path(__file__).resolve().parent.parent
BASE = {"app/main.py": "from fastapi import FastAPI\n\nfrom app import coupons\n\napp = FastAPI()\n\n\n"
                       "@app.post('/c')\ndef c(code: str):\n    return coupons.apply(code)\n"}
CHANGED = {"app/coupons.py": "def apply(code):\n    return code == 'SAVE10'\n"}


def _ws(files_changed=CHANGED):
    b = bundle(BASE, files_changed, ["x"])
    return materialise(parse_diff(b.diff_text), b.snapshot)


def _shape(idx):
    return {p: sorted((s.key, s.kind, s.parent, tuple(sorted(s.calls))) for s in fi.symbols)
            for p, fi in idx.files.items()}


def test_an_unchanged_file_is_never_parsed_twice():
    cache = IndexCache()
    first = build_index(_ws(), cache)
    assert cache.hits == 0 and cache.misses == len(first.files)
    second = build_index(_ws(), cache)
    assert cache.hits == len(first.files) and _shape(first) == _shape(second) == _shape(build_index(_ws(), None))
    build_index(_ws({"app/coupons.py": CHANGED["app/coupons.py"] + "\n\ndef extra():\n    return 1\n"}), cache)
    assert cache.misses == len(first.files) + 1                     # only the edited file is re-indexed


def test_cached_indexes_are_fresh_copies():
    cache = IndexCache()
    a = build_index(_ws(), cache)
    next(iter(a.files.values())).symbols[0].calls.add("INJECTED")   # a run that mutated its index
    b = build_index(_ws(), cache)
    assert all("INJECTED" not in s.calls for fi in b.files.values() for s in fi.symbols)


def test_a_different_indexer_version_never_reuses_entries():
    old, new = IndexCache(version="old"), IndexCache(version="new")
    fv = next(iter(_ws().files.values()))
    assert old.key(fv.path, fv.role, fv.language or "", fv.text) != new.key(fv.path, fv.role, fv.language or "", fv.text)


def test_verdicts_are_identical_with_and_without_the_cache():
    spec = importlib.util.spec_from_file_location("benchmark_v3_cache", ROOT / "scripts" / "benchmark_v3.py")
    bench = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(bench)
    cases = json.loads((ROOT / "evals" / "v3" / "dev" / "cases.json").read_text())

    def strip(d):
        if isinstance(d, dict):
            # the seal covers timings too, so it differs run to run; the input manifest must not
            return {k: strip(v) for k, v in d.items()
                    if not k.endswith("_ms") and k not in ("stages", "latency_ms", "integrity")}
        if isinstance(d, list):
            return [strip(x) for x in d]
        return d
    DEFAULT_CACHE.clear()
    cold = [strip(verify(bench.dev_bundle(c), EngineOptions()).to_dict()) for c in cases]
    warm = [strip(verify(bench.dev_bundle(c), EngineOptions()).to_dict()) for c in cases]
    assert DEFAULT_CACHE.stats()["hits"] > 0
    assert cold == warm


# --- snapshot store ------------------------------------------------------------------------------------------------
SHA = "a" * 40


def _snap(content: str = "x = 1\n", rev: str = SHA, fetched: bool = True) -> RepoSnapshot:
    m = SnapshotManifest(revision=rev)
    m.record("a.py", "included" if fetched else "not_fetched", content=content.encode() if fetched else None)
    return RepoSnapshot(files={"a.py": content} if fetched else {}, complete=fetched, all_paths=["a.py"],
                        revision=rev, manifest=m)


def test_store_is_commit_addressed_and_immutable():
    store = SnapshotStore()
    key = (1, "org/repo", SHA)
    first = _snap()
    assert store.put(key, first) is first and store.get(key) is first
    with pytest.raises(SnapshotIntegrityError):
        store.put(key, _snap("x = 2\n"))              # same commit, different content: refused
    assert store.get(key) is first


def test_store_keeps_tenants_apart_and_only_whole_repository_snapshots():
    store = SnapshotStore()
    store.put((1, "org/repo", SHA), _snap())
    assert store.get((2, "org/repo", SHA)) is None   # another installation never sees it
    store.put((1, "org/other", SHA), _snap(fetched=False))
    assert store.get((1, "org/other", SHA)) is None  # a selection (files not fetched) is not commit-addressed
    store.put((1, "org/short", "abc123"), _snap(rev="abc123"))
    assert store.get((1, "org/short", "abc123")) is None


def test_store_expires_evicts_and_forgets():
    store = SnapshotStore(ttl_seconds=0.01)
    store.put((1, "org/repo", SHA), _snap())
    time.sleep(0.02)
    assert store.get((1, "org/repo", SHA)) is None
    small = SnapshotStore(max_bytes=20)
    small.put((1, "r/a", SHA), _snap("a = 1\n"))
    small.put((1, "r/b", SHA), _snap("b = 222222222\n"))   # fits alone, not with r/a
    assert small.get((1, "r/a", SHA)) is None and small.get((1, "r/b", SHA)) is not None
    assert small.stats()["bytes"] <= 20
    keep = SnapshotStore()
    keep.put((1, "r/a", SHA), _snap())
    keep.put((2, "r/a", SHA), _snap())
    assert keep.forget_installation(1) == 1 and keep.get((1, "r/a", SHA)) is None
    assert keep.get((2, "r/a", SHA)) is not None


def test_provider_reuses_a_stored_commit_across_runs(monkeypatch):
    from app.verification.v3 import snapshot_store

    monkeypatch.setattr(snapshot_store, "STORE", SnapshotStore())
    fetches: list[str] = []

    class Counting(GitHubContextProvider):
        def _snapshot(self, head_sha, touched):
            fetches.append(head_sha)
            return _snap(rev=head_sha)
    Counting(7, "org/repo").snapshot(SHA, ["a.py"])
    Counting(7, "org/repo").snapshot(SHA, ["b.py"])   # a later run at the same commit
    Counting(8, "org/repo").snapshot(SHA, ["a.py"])   # another installation fetches its own
    assert fetches == [SHA, SHA]


# --- exact speedups ------------------------------------------------------------------------------------------------
def test_strip_comment_fast_path_matches_the_full_lexer():
    from app.verification.v3.lang import _strip_comment, strip_comment

    lines = ["x = 1   ", "return a + b", "url = 'http://x/y'  # c", "a // b", "s = \"#not\" # yes", "f(a) /* c */ + g",
             "plain words only", "", "   "]
    for ln in lines:
        for lang in ("python", "typescript", "php", "ruby", None):
            assert strip_comment(ln, lang) == _strip_comment.__wrapped__(ln, lang)


def test_route_table_answers_like_a_fresh_scan_and_hands_out_copies():
    from app.verification.v3.tests_analysis import RouteTable

    b = bundle({"src/server.js": "const app = express()\napp.post('/c', applyCoupon)\n"},
               {"src/coupons.js": "export function applyCoupon(req, res) {\n  return res.json(1)\n}\n"}, ["x"])
    ws = materialise(parse_diff(b.diff_text), b.snapshot)
    idx = build_index(ws, None)
    table = RouteTable(ws, idx, [])
    first = table.handlers("/c", "post")
    assert any(k.startswith("src/coupons.js::applyCoupon@") for k in first)
    assert table.handlers("/c", "get") == set()           # registered for POST only
    first.add("INJECTED")
    assert "INJECTED" not in table.handlers("/c", "post")  # the memo is not shared with callers
    assert RouteTable(ws, idx, []).handlers("/c", "post") == table.handlers("/c", "post")
