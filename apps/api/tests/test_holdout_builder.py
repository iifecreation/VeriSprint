"""The holdout case builder: real git input, engine-visible output only, no labels accepted."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


builder = _load("build_holdout_cases")


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _commit(repo: Path, files: dict[str, str], message: str) -> str:
    for p, text in files.items():
        f = repo / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=curator", "-c", "user.email=curator@example.invalid", "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def shop(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "shop"
    repo.mkdir()
    _git(repo, "init", "-q")
    base = _commit(repo, {"shop/__init__.py": "", "shop/urls.py": "urlpatterns = []\n",
                          "README.md": "# shop\n"}, "initial")
    head = _commit(repo, {"shop/coupons.py": "def apply_coupon(code):\n    return code == 'SAVE10'\n",
                          "shop/tests/test_coupons.py": "from shop.coupons import apply_coupon\n\n\n"
                                                        "def test_valid():\n    assert apply_coupon('SAVE10')\n"},
                   "Add coupon codes\n\nFully tested and production ready.")
    return repo, base, head


def _spec(repo: Path, base: str, head: str, **case_extra) -> dict:
    case = {"id": "H-001", "repository": "shop-real", "base": base, "head": head,
            "requirement": {"title": "Coupon codes", "category": "billing",
                            "acceptance_criteria": ["A valid code is accepted"]}}
    case.update(case_extra)
    return {"repositories": {"shop-real": {"path": str(repo), "language": "python"}}, "cases": [case]}


def test_builds_a_case_from_real_commits_with_the_whole_tree(shop, tmp_path):
    repo, base, head = shop
    junit = tmp_path / "report.xml"
    junit.write_text('<testsuite><testcase name="test_valid" file="shop/tests/test_coupons.py"/>'
                     '<testcase name="test_expired" file="shop/tests/test_coupons.py"><failure/></testcase></testsuite>')
    [case] = builder.build(_spec(repo, base[:10], "HEAD", junit=str(junit)))
    assert case["base"] == base and case["head"] == head            # short refs resolved to full commits
    assert "+def apply_coupon(code):" in case["diff_text"] and case["diff_complete"]
    assert case["snapshot"]["complete"] is True
    assert set(case["snapshot"]["files"]) >= {"shop/coupons.py", "shop/urls.py", "shop/tests/test_coupons.py"}
    assert "README.md" not in case["snapshot"]["files"]           # docs are not engine input, as in production
    assert case["claims"] == ["Add coupon codes\n\nFully tested and production ready."]
    assert case["test_runs"] == [
        {"name": "test_valid", "path": "shop/tests/test_coupons.py", "outcome": "passed", "source": "ci"},
        {"name": "test_expired", "path": "shop/tests/test_coupons.py", "outcome": "failed", "source": "ci"}]
    assert not builder._forbidden(case, "case")                      # nothing answer-like in the output


def test_built_cases_run_through_the_release_gate_bundle(shop):
    repo, base, head = shop
    [case] = builder.build(_spec(repo, base, head))
    bench = _load("benchmark_v3")
    from app.verification.v3.pipeline import EngineOptions, verify

    v = verify(bench.dev_bundle(case), EngineOptions())
    assert v.status in {"verified", "partial", "contradicted", "missing", "inconclusive", "unverifiable", "blocked"}


@pytest.mark.parametrize("extra", [
    {"verdict": "verified"},
    {"requirement": {"title": "Coupons", "expected_status": "partial"}},
    {"notes": "reviewer thinks this is fine"},
])
def test_a_spec_carrying_an_answer_is_refused(shop, extra):
    repo, base, head = shop
    spec = _spec(repo, base, head)
    spec["cases"][0].update(extra)
    with pytest.raises(builder.SpecError):
        builder.build(spec)


def test_a_development_repository_cannot_enter_the_holdout(shop):
    repo, base, head = shop
    dev = json.loads(builder.DEV_CASES.read_text())
    used = (dev if isinstance(dev, list) else dev["cases"])[0]["repository"]
    spec = _spec(repo, base, head)
    spec["repositories"] = {used: spec["repositories"]["shop-real"]}
    spec["cases"][0]["repository"] = used
    with pytest.raises(builder.SpecError, match="development"):
        builder.build(spec)


def test_same_commit_and_unknown_commit_are_refused(shop):
    repo, _, head = shop
    with pytest.raises(builder.SpecError):
        builder.build(_spec(repo, head, head))
    with pytest.raises(subprocess.CalledProcessError):
        builder.build(_spec(repo, "0" * 40, head))


def test_a_repository_over_the_file_limit_is_marked_incomplete(shop):
    repo, base, head = shop
    [case] = builder.build(_spec(repo, base, head), max_files=1)
    assert case["snapshot"] == {"files": {}, "complete": False}


def test_manifest_draft_leaves_attestations_to_the_curator(shop):
    repo, base, head = shop
    spec = _spec(repo, base, head)
    draft = builder.manifest_draft(spec, b"[]\n")
    assert draft["protocol"] == "v3-holdout-1" and draft["case_count"] == 1
    assert draft["repositories"][0]["license_ok"] == "TO CONFIRM"   # never asserted by the tool
