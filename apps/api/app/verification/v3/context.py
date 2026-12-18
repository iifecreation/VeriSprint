"""Repository context for engine v3 (root cause RC2-3: the production adapter supplied no repository).

A diff alone cannot show that new code is registered, configured, enabled or
tested by unchanged files. The loader reads the post-change tree at the head
commit and fetches the files that can establish those facts:

1. every file the change touches (post-change content);
2. registration and entry files (routes, urls, app/main/server, providers, schedulers);
3. configuration that can define feature flags (settings, config, .env.example, feature files);
4. dependency manifests;
5. test files whose path or name refers to a touched module;
6. files whose path names a touched module (`api/mod7_views.py` for `domain/mod7/...`): callers usually do.

When every relevant file fits in the budget, all of them are taken. Where it is available, the whole repository
is read from one tarball instead (`load_archive_snapshot`), so callers anywhere are visible; selection is the
fallback for repositories over the archive limits.

The snapshot is marked complete only when every source/test/config file in
the tree was fetched; otherwise absent callers mean *unknown*. Selection is a
pure function (`select_context_paths`) so it can be tested without GitHub.
"""
from __future__ import annotations

import io
import logging
import posixpath
import re
import tarfile
from collections.abc import Callable, Iterable

from app.verification.v3.lang import role_of
from app.verification.v3.manifest import (
    BINARY,
    EXCLUDED_VENDOR,
    INCLUDED,
    NOT_ANALYSED,
    NOT_FETCHED,
    TOO_LARGE,
    UNREADABLE,
    UNSUPPORTED,
    SnapshotManifest,
    unsupported_language,
)
from app.verification.v3.model import RepoSnapshot

logger = logging.getLogger(__name__)

_ENTRY = re.compile(
    r"(?:^|/)(?:main|app|wsgi|asgi|manage|server|index|cli|worker|celery|tasks|urls|routes?|router|kernel|console|"
    r"application|bootstrap|middleware|schedule|scheduler|jobs|instrumentation)\.[a-z]+$|(?:^|/)routes/[^/]+$|"
    r"(?:^|/)app/Providers/[^/]+\.php$|(?:^|/)config/routes\.rb$|(?:^|/)cmd/[^/]+/main\.go$|"
    r"(?:^|/)app/(?:.+/)?(?:page|route|layout)\.(?:tsx|jsx|ts|js)$")
_CONFIG = re.compile(
    r"(?:^|/)(?:settings|config|configuration|features?|flags?|feature_flags|constants)(?:/[^/]+|\.[a-z]+)$|"
    r"(?:^|/)\.env(?:\.example|\.sample|\.production|\.defaults)?$|(?:^|/)config/[^/]+\.(?:php|ya?ml|json|py|ts|js)$")
_MANIFEST = re.compile(r"(?:^|/)(?:package\.json|requirements[^/]*\.txt|pyproject\.toml|composer\.json|go\.mod|"
                       r"Gemfile|pom\.xml|build\.gradle(?:\.kts)?)$")
_SKIP = re.compile(r"(?:^|/)(?:node_modules|vendor|dist|build|\.git|\.venv|venv|__pycache__|coverage|\.next)/")


def _stem(path: str) -> str:
    return posixpath.splitext(posixpath.basename(path))[0].lower()


# Path words too common to say that a file belongs to the changed module.
_GENERIC_PARTS = frozenset({"src", "app", "apps", "lib", "libs", "pkg", "internal", "cmd", "api", "apis", "core",
                            "common", "shared", "domain", "domains", "services", "service", "helpers", "helper",
                            "utils", "util", "models", "model", "views", "view", "controllers", "controller",
                            "components", "component", "pages", "routes", "handlers", "handler", "tests", "test",
                            "spec", "specs", "index", "main", "init", "__init__", "modules", "module", "features",
                            "http", "server", "client", "web", "frontend", "backend", "packages"})


def _path_tokens(path: str) -> set[str]:
    parts = re.split(r"[/_.\-]+", posixpath.splitext(path.lower())[0])
    return {p for p in parts if len(p) >= 3 and p not in _GENERIC_PARTS and not p.isdigit()}


def _relevant(path: str) -> bool:
    return role_of(path) in ("source", "test", "config", "manifest", "template")


def select_context_paths(tree: Iterable[str], touched: Iterable[str], max_files: int) -> tuple[list[str], bool]:
    """Choose which tree paths to fetch. Returns (paths in priority order, complete)."""
    tree_l = [p for p in tree if not _SKIP.search("/" + p)]
    touched_l = [p for p in touched if p in set(tree_l)]
    relevant = [p for p in tree_l if role_of(p) in ("source", "test", "config", "manifest", "template")]
    stems = {_stem(p) for p in touched_l} - {"index", "main", "init", "__init__", "utils", "helpers"}
    chosen: list[str] = []
    seen: set[str] = set()

    def take(paths: Iterable[str]) -> None:
        for p in paths:
            if p not in seen and len(chosen) < max_files:
                seen.add(p)
                chosen.append(p)

    if len(relevant) <= max_files:      # everything fits: no reason to guess
        take(touched_l)
        take(relevant)
        return chosen, True
    take(touched_l)
    take(p for p in relevant if _MANIFEST.search(p))
    take(p for p in relevant if _ENTRY.search(p))
    take(p for p in relevant if _CONFIG.search(p))
    take(p for p in relevant if role_of(p) == "test" and any(s and s in p.lower() for s in stems))
    module_words = set().union(*(_path_tokens(p) for p in touched_l)) if touched_l else set()
    take(p for p in relevant if role_of(p) == "source" and _path_tokens(p) & module_words)
    # Remaining source files in the touched files' directories (siblings often register or call them).
    dirs = {posixpath.dirname(p) for p in touched_l}
    take(p for p in relevant if posixpath.dirname(p) in dirs)
    complete = all(p in seen for p in relevant)
    return chosen, complete


def load_snapshot(
    *,
    list_tree: Callable[[], list[str]],
    read_file: Callable[[str], str | None],
    touched: list[str],
    max_files: int,
    revision: str | None,
    max_bytes: int = 400_000,
) -> RepoSnapshot:
    """Fetch the selected files. Any failure leaves the snapshot incomplete, never fabricated."""
    try:
        tree = list_tree()
    except Exception:  # noqa: BLE001 — no tree listing: empty, incomplete snapshot
        return RepoSnapshot(files={}, complete=False, all_paths=[], revision=revision)
    paths, complete = select_context_paths(tree, touched, max_files)
    manifest = SnapshotManifest(revision=revision)
    for p in tree:          # what selection left out, and why
        if _SKIP.search("/" + p):
            manifest.record(p, EXCLUDED_VENDOR)
        elif _relevant(p):
            manifest.record(p, NOT_FETCHED)
        else:
            manifest.record(p, UNSUPPORTED if unsupported_language(p) else NOT_ANALYSED)
    files: dict[str, str] = {}
    for p in paths:
        try:
            text = read_file(p)
        except Exception:  # noqa: BLE001 — an unreadable file makes the snapshot incomplete
            text = None
        if text is None or len(text) > max_bytes:
            complete = False
            manifest.record(p, UNREADABLE if text is None else TOO_LARGE, size=None if text is None else len(text))
            continue
        files[p] = text
        manifest.record(p, INCLUDED, content=text.encode("utf-8", errors="replace"))
    return RepoSnapshot(files=files, complete=complete, all_paths=list(tree), revision=revision, manifest=manifest)


def load_archive_snapshot(archive: bytes, *, revision: str | None, max_files: int,
                          max_bytes: int = 400_000) -> RepoSnapshot | None:
    """Whole-repository snapshot from a gzipped tarball (GitHub's archive of one commit), read in memory.

    Returns None when the archive cannot be used (unreadable, or more relevant files than `max_files`), so the
    caller falls back to selection. Nothing is written to disk; links and special files are ignored, and member
    names are only used as dictionary keys. Relevant files that are too large or not text make it incomplete.
    """
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            return _read_tar(tar, revision=revision, max_files=max_files, max_bytes=max_bytes)
    except (tarfile.TarError, OSError, EOFError):
        return None


def _read_tar(tar: tarfile.TarFile, *, revision: str | None, max_files: int, max_bytes: int) -> RepoSnapshot | None:
    members = tar.getmembers()
    files: dict[str, str] = {}
    all_paths: list[str] = []
    complete = True
    relevant = 0
    manifest = SnapshotManifest(revision=revision)
    for m in members:
        if not m.isfile():
            continue
        path = m.name.split("/", 1)[1] if "/" in m.name else m.name     # drop "<owner>-<repo>-<sha>/"
        if not path or path.startswith("/") or ".." in path.split("/"):
            continue
        all_paths.append(path)
        if _SKIP.search("/" + path):
            manifest.record(path, EXCLUDED_VENDOR, size=m.size)
            continue
        if not _relevant(path):
            manifest.record(path, UNSUPPORTED if unsupported_language(path) else NOT_ANALYSED, size=m.size)
            continue
        relevant += 1
        if relevant > max_files:
            return None
        if m.size > max_bytes:
            complete = False
            manifest.record(path, TOO_LARGE, size=m.size)
            continue
        fh = tar.extractfile(m)
        raw = fh.read() if fh else None
        if raw is None or b"\x00" in raw[:4096]:
            complete = False
            manifest.record(path, UNREADABLE if raw is None else BINARY, size=m.size)
            continue
        files[path] = raw.decode("utf-8", errors="replace")
        manifest.record(path, INCLUDED, content=raw)
    return RepoSnapshot(files=files, complete=complete, all_paths=all_paths, revision=revision, manifest=manifest)


def _download_capped(url: str, max_bytes: int) -> bytes | None:
    import httpx

    buf = bytearray()
    with httpx.stream("GET", url, follow_redirects=True, timeout=60.0) as resp:
        if resp.status_code != 200:
            return None
        for chunk in resp.iter_bytes():
            buf.extend(chunk)
            if len(buf) > max_bytes:
                return None
    return bytes(buf)


def github_snapshot(installation_id: int, repo_full_name: str, sha: str, touched: list[str],
                    max_files: int, *, archive_max_mb: int = 0, full_max_files: int = 0) -> RepoSnapshot:
    """Read-only snapshot of `repo_full_name` at commit `sha` via the GitHub App installation.

    With `archive_max_mb` and `full_max_files` set, the whole repository is read from one tarball when it is
    within both limits; otherwise (or if that fails) the selected files are fetched one by one."""
    from app.integrations.github_client import get_installation_client

    repo = get_installation_client(installation_id).get_repo(repo_full_name)
    if archive_max_mb > 0 and full_max_files > 0:
        try:
            data = _download_capped(repo.get_archive_link("tarball", ref=sha), archive_max_mb * 1_000_000)
            snap = load_archive_snapshot(data, revision=sha, max_files=full_max_files) if data else None
            if snap is not None:
                return snap
        except Exception:  # noqa: BLE001 — archive unavailable: fall back to selected files
            logger.info("v3 archive snapshot unavailable for %s@%s; using selected files", repo_full_name, sha[:10])

    def list_tree() -> list[str]:
        tree = repo.get_git_tree(sha, recursive=True)
        if getattr(tree, "raw_data", {}).get("truncated"):
            raise RuntimeError("tree listing truncated")
        return [e.path for e in tree.tree if e.type == "blob"]

    def read_file(path: str) -> str | None:
        content = repo.get_contents(path, ref=sha)
        if isinstance(content, list) or getattr(content, "encoding", "base64") != "base64":
            return None
        return content.decoded_content.decode("utf-8", errors="replace")

    return load_snapshot(list_tree=list_tree, read_file=read_file, touched=touched, max_files=max_files,
                         revision=sha)
