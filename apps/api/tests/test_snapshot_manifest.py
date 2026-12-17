"""Snapshot completeness manifest: every path at the revision gets a status; gaps are named, not just counted."""
from __future__ import annotations

import io
import tarfile

from app.verification.v3.context import _read_tar, load_snapshot
from app.verification.v3.manifest import SnapshotManifest
from app.verification.v3.model import RepoSnapshot, VerificationBundle
from app.verification.v3.pipeline import EngineOptions, verify

FILES = {
    "src/app.py": b"from src.coupons import apply\n\napply(1)\n",
    "src/coupons.py": b"def apply(x):\n    return x\n",
    "node_modules/lib/index.js": b"module.exports = 1\n",
    "README.md": b"# readme\n",
    "assets/logo.png": b"\x89PNG\x00\x00",
    "src/huge.py": b"x = 1\n" * 200,
    "src/blob.py": b"\x00\x01binary",
    "native/ext.c": b"int main(void) { return 0; }\n",
}


def _tar(files: dict[str, bytes]) -> tarfile.TarFile:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for path, data in files.items():
            info = tarfile.TarInfo(f"org-repo-abc/{path}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    buf.seek(0)
    return tarfile.open(fileobj=buf, mode="r")


def test_archive_snapshot_records_a_status_for_every_path():
    snap = _read_tar(_tar(FILES), revision="c0ffee", max_files=100, max_bytes=500)
    assert snap is not None and snap.manifest is not None
    status = {p: e.status for p, e in snap.manifest.entries.items()}
    assert status == {
        "src/app.py": "included", "src/coupons.py": "included",
        "node_modules/lib/index.js": "excluded_vendor", "README.md": "not_analysed", "assets/logo.png": "not_analysed",
        "src/huge.py": "too_large", "src/blob.py": "binary", "native/ext.c": "unsupported_language",
    }
    assert snap.complete is False and snap.manifest.complete is False        # the flag and the manifest agree
    assert snap.manifest.gaps() == ["src/blob.py", "src/huge.py"]
    included = snap.manifest.entries["src/coupons.py"]
    assert included.size == len(FILES["src/coupons.py"]) and len(included.sha256 or "") == 64


def test_unsupported_languages_do_not_make_the_snapshot_incomplete_but_are_reported():
    files = {k: v for k, v in FILES.items() if k not in ("src/huge.py", "src/blob.py")}
    snap = _read_tar(_tar(files), revision="c0ffee", max_files=100, max_bytes=500)
    assert snap is not None and snap.complete and snap.manifest and snap.manifest.complete
    [limit] = snap.manifest.limitations()
    assert "native/ext.c" in limit and "cannot analyse" in limit


def test_digest_identifies_the_exact_content_and_revision():
    a = _read_tar(_tar(FILES), revision="r1", max_files=100, max_bytes=500)
    b = _read_tar(_tar(FILES), revision="r1", max_files=100, max_bytes=500)
    changed = _read_tar(_tar({**FILES, "src/coupons.py": b"def apply(x):\n    return x * 2\n"}),
                        revision="r1", max_files=100, max_bytes=500)
    other_rev = _read_tar(_tar(FILES), revision="r2", max_files=100, max_bytes=500)
    assert a and b and changed and other_rev
    assert a.manifest and b.manifest and changed.manifest and other_rev.manifest
    assert a.manifest.digest() == b.manifest.digest()
    assert a.manifest.digest() != changed.manifest.digest()
    assert a.manifest.digest() != other_rev.manifest.digest()


def test_selected_snapshot_names_files_it_did_not_fetch_or_could_not_read():
    tree = [f"pkg/mod{i}.py" for i in range(8)] + ["pkg/touched.py", "vendor/x.php", "docs/a.md"]

    def read(p: str) -> str | None:
        if p == "pkg/mod0.py":
            raise OSError("boom")
        return "x = 1\n"
    snap = load_snapshot(list_tree=lambda: tree, read_file=read, touched=["pkg/touched.py"], max_files=4,
                         revision="abc")
    assert snap.manifest is not None and not snap.complete and not snap.manifest.complete
    status = {p: e.status for p, e in snap.manifest.entries.items()}
    assert status["pkg/touched.py"] == "included"
    assert status["vendor/x.php"] == "excluded_vendor" and status["docs/a.md"] == "not_analysed"
    assert sum(s == "not_fetched" for s in status.values()) == len(tree) - 2 - 4
    assert status["pkg/mod0.py"] in ("unreadable", "not_fetched")
    summary = snap.manifest.summary()
    assert summary["gaps_total"] == len(snap.manifest.gaps()) and summary["revision"] == "abc"


def test_a_verdict_carries_the_manifest_and_names_what_was_missing():
    snap = _read_tar(_tar(FILES), revision="c0ffee", max_files=100, max_bytes=500)
    assert snap is not None
    diff = ("diff --git a/src/coupons.py b/src/coupons.py\n--- a/src/coupons.py\n+++ b/src/coupons.py\n"
            "@@ -1,2 +1,2 @@\n def apply(x):\n-    return 0\n+    return x\n")
    v = verify(VerificationBundle(title="Apply returns its input", acceptance_criteria=["apply returns x"],
                                  diff_text=diff, snapshot=snap), EngineOptions())
    cov = v.to_dict()["coverage"]["snapshot"]
    assert cov["revision"] == "c0ffee" and cov["digest"] == snap.manifest.digest() and cov["complete"] is False
    assert {g["path"] for g in cov["gaps"]} == {"src/huge.py", "src/blob.py"}
    assert any("src/blob.py" in lim for lim in v.limitations)
    assert v.status != "verified"


def test_a_bundle_without_a_manifest_says_so():
    v = verify(VerificationBundle(title="t", acceptance_criteria=["x returns 1"], snapshot=RepoSnapshot()),
               EngineOptions())
    assert v.to_dict()["coverage"]["snapshot"] == {"revision": None, "manifest": None}


def test_manifest_refuses_an_unknown_status():
    import pytest
    with pytest.raises(ValueError):
        SnapshotManifest().record("a.py", "probably_fine")
