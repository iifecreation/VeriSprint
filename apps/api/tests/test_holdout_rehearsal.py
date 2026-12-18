"""Rehearsal of the whole blind-holdout chain on a scratch repository, before people spend weeks labelling.

build cases → manifest → packets → two reviewers → check → adjudicate → predict → seal → citation audit → score.
The result must be NOT PASSED (two cases cannot meet the size gates) without any step failing to run.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str, alias: str):
    spec = importlib.util.spec_from_file_location(alias, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _commit(repo: Path, files: dict[str, str], message: str) -> str:
    for p, text in files.items():
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        (repo / p).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=c", "-c", "user.email=c@example.invalid", "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _run(gate, *argv: str) -> int:
    old = sys.argv
    sys.argv = ["v3_release_gate.py", *argv]
    try:
        return gate.main()
    finally:
        sys.argv = old


@pytest.fixture
def rehearsal(tmp_path, monkeypatch):
    gate = _load("v3_release_gate", "v3_release_gate_rehearsal")
    # A developer's checkout usually has uncommitted work; the clean-tree refusal is tested on its own below.
    monkeypatch.setattr(gate, "engine_tree_dirty", list)
    builder = _load("build_holdout_cases", "build_holdout_cases_rehearsal")
    hold = tmp_path / "holdout"
    (hold / "labels").mkdir(parents=True)
    monkeypatch.setattr(gate, "HOLD", hold)
    monkeypatch.setattr(gate, "LABELS", hold / "labels")
    monkeypatch.setattr(gate, "AUDIT", hold / "labels" / "citation_audit.csv")

    repo = tmp_path / "rehearsal-shop"
    repo.mkdir()
    _git(repo, "init", "-q")
    base = _commit(repo, {
        "shop/__init__.py": "",
        "shop/app.py": "from flask import Flask\n\napp = Flask(__name__)\n\nfrom shop import routes  # noqa: E402,F401\n",
        "shop/routes.py": "from shop.app import app\n",
        "requirements.txt": "flask\n"}, "initial")
    wired = _commit(repo, {
        "shop/coupons.py": "def apply_coupon(total, code):\n    if code == 'SAVE10':\n        return total * 0.9\n"
                           "    raise ValueError('invalid coupon')\n",
        "shop/routes.py": "from flask import request\n\nfrom shop.app import app\nfrom shop.coupons import apply_coupon\n\n\n"
                          "@app.post('/checkout')\ndef checkout():\n"
                          "    return {'total': apply_coupon(float(request.json['total']), request.json['code'])}\n",
        "tests/test_coupons.py": "import pytest\n\nfrom shop.coupons import apply_coupon\n\n\n"
                                 "def test_valid_code_discounts():\n    assert apply_coupon(100, 'SAVE10') == 90\n\n\n"
                                 "def test_invalid_code_rejected():\n    with pytest.raises(ValueError):\n"
                                 "        apply_coupon(100, 'NOPE')\n"}, "Add coupon codes at checkout")
    dead = _commit(repo, {
        "shop/admin.py": "def require_admin(user):\n    if not user.get('is_admin'):\n        raise PermissionError\n"
                         "    return user\n"}, "Restrict refunds to admins (done)")
    junit = tmp_path / "junit.xml"
    junit.write_text('<testsuite><testcase name="test_valid_code_discounts" file="tests/test_coupons.py"/>'
                     '<testcase name="test_invalid_code_rejected" file="tests/test_coupons.py"/></testsuite>')
    spec = {"repositories": {"rehearsal-shop": {"path": str(repo), "language": "python"}}, "cases": [
        {"id": "R-001", "repository": "rehearsal-shop", "base": base, "head": wired, "junit": str(junit),
         "requirement": {"title": "Coupon codes at checkout", "category": "billing",
                         "acceptance_criteria": ["A valid code SAVE10 takes 10% off the total",
                                                 "An invalid code is rejected"]}},
        {"id": "R-002", "repository": "rehearsal-shop", "base": wired, "head": dead,
         "requirement": {"title": "Only admins can issue refunds", "category": "auth",
                         "acceptance_criteria": ["A non-admin user cannot issue a refund"]}}]}
    data = (json.dumps(builder.build(spec), indent=1, sort_keys=True) + "\n").encode()
    (hold / "cases.json").write_bytes(data)
    draft = builder.manifest_draft(spec, data)
    draft["engine_commit_frozen"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    # The curator's confirmations (test values): licences checked, repositories new, three attested people.
    draft["curator"] = "rehearsal curator"
    draft["repositories"] = [{**r, "license_ok": True, "never_used_in_development": True} for r in draft["repositories"]]
    draft["reviewers"] = {r: {"id": f"person-{r}", "labelled_without_ai_assistance": True,
                              "not_an_engine_developer": True} for r in ("reviewer_a", "reviewer_b", "adjudicator")}
    (hold / "manifest.json").write_text(json.dumps(draft))
    return gate


def _labels(gate, name: str, rows: dict[str, tuple[str, str]]) -> None:
    with (gate.LABELS / f"{name}.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["case_id", "verdict", "critical", "notes"])
        w.writerows([[cid, v, c, ""] for cid, (v, c) in rows.items()])


def test_the_whole_holdout_chain_runs_and_fails_closed_on_a_tiny_set(rehearsal, capsys):
    gate = rehearsal
    assert _run(gate, "status") == 0
    assert _run(gate, "packets") == 0
    # Reviewers disagree on R-002's verdict; the adjudicator resolves it.
    _labels(gate, "reviewer_a", {"R-001": ("verified", "y"), "R-002": ("missing", "y")})
    _labels(gate, "reviewer_b", {"R-001": ("verified", "y"), "R-002": ("contradicted", "y")})
    _labels(gate, "resolved", {})
    assert _run(gate, "check-labels") == 1
    assert _run(gate, "adjudication-sheet") == 0
    _labels(gate, "resolved", {"R-002": ("missing", "y")})
    assert _run(gate, "check-labels") == 0

    cases = gate.HOLD / "cases.json"
    original = cases.read_bytes()
    cases.write_bytes(original.replace(b"Coupon codes at checkout", b"Coupon codes at checkout!"))
    with pytest.raises(SystemExit, match="does not match the manifest hash"):
        _run(gate, "predict")                                    # cases edited after the manifest: refused
    cases.write_bytes(original)
    assert _run(gate, "predict") == 0
    pred = json.loads((gate.HOLD / "predictions.json").read_text())
    assert set(pred["predictions"]) == {"R-001", "R-002"}
    assert len(pred["engine_code_digest"]) == 64 and set(pred["detail"]) == {"R-001", "R-002"}
    assert len((gate.HOLD / "prediction_runs.jsonl").read_text().splitlines()) == 1
    assert pred["predictions"]["R-002"] != "verified"          # an unwired admin check is never approved
    assert pred["verified_under_fault"] == []

    assert _run(gate, "seal") == 0
    with pytest.raises(SystemExit, match="predictions must be produced before sealing"):
        _run(gate, "predict")                                    # no re-predicting once labels are sealed
    assert _run(gate, "audit-sheet") == 0
    with (gate.LABELS / "citation_audit_template.csv").open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    with gate.AUDIT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=gate.AUDIT_FIELDS)
        w.writeheader()
        w.writerows([{**r, "answer": "yes"} for r in rows])
    assert _run(gate, "seal-audit") == 0

    capsys.readouterr()
    assert _run(gate, "score") == 1                              # too few cases: the gate cannot pass
    out = capsys.readouterr().out
    assert "PASS  every_case_labelled: 2/2" in out
    assert "FAIL  cases_scored" in out and "RELEASE GATE: NOT PASSED" in out
    # The schema itself requires 150 cases and 5 repositories, so a rehearsal manifest is rightly invalid.
    assert "FAIL  manifest_valid: 2 problem(s), e.g. case_count: 2 is less than the minimum of 150" in out
    assert "PASS  single_engine_commit: 1 prediction run(s)" in out
    assert "FAIL  repositories_scored: 1" in out and "FAIL  max_repository_share: 1.0" in out
    assert "REPORT  repository rehearsal-shop: 2 case(s)" in out and "verified_by_evidence_level" in out

    # Had the holdout ever been predicted by another engine, the run would not count.
    with (gate.HOLD / "prediction_runs.jsonl").open("a") as fh:
        fh.write(json.dumps({"engine_commit": "f" * 40, "engine_code_digest": "0" * 64}) + "\n")
    capsys.readouterr()
    assert _run(gate, "score") == 1
    assert "FAIL  single_engine_commit: 2 prediction run(s), 2 engine version(s)" in capsys.readouterr().out


def test_predict_refuses_without_a_freeze_off_the_frozen_commit_or_with_engine_changes(rehearsal, tmp_path, monkeypatch):
    gate = rehearsal
    manifest = gate.HOLD / "manifest.json"
    m = json.loads(manifest.read_text())
    frozen = m.pop("engine_commit_frozen")
    manifest.write_text(json.dumps(m))
    with pytest.raises(SystemExit, match="freeze the engine first"):
        _run(gate, "predict")
    manifest.write_text(json.dumps({**m, "engine_commit_frozen": "e" * 40}))
    with pytest.raises(SystemExit, match="is not the frozen engine commit"):
        _run(gate, "predict")
    manifest.write_text(json.dumps({**m, "engine_commit_frozen": frozen}))
    monkeypatch.setattr(gate, "engine_tree_dirty", lambda: [" M app/verification/v3/verdict.py"])
    with pytest.raises(SystemExit, match="uncommitted changes"):
        _run(gate, "predict")
    assert not (gate.HOLD / "predictions.json").exists()


def test_engine_tree_dirty_sees_uncommitted_engine_files_only(tmp_path, monkeypatch):
    gate = _load("v3_release_gate", "v3_release_gate_dirty")
    repo = tmp_path / "api"
    repo.mkdir()
    _git(repo, "init", "-q")
    _commit(repo, {"app/engine.py": "X = 1\n", "notes.txt": "n\n"}, "engine")
    monkeypatch.setattr(gate, "ROOT", repo)
    assert gate.engine_tree_dirty() == []
    (repo / "notes.txt").write_text("changed\n")
    assert gate.engine_tree_dirty() == []                         # not engine code
    (repo / "app" / "engine.py").write_text("X = 2\n")
    assert gate.engine_tree_dirty() == [" M app/engine.py"]
    (repo / "app" / "new_rule.py").write_text("Y = 1\n")
    assert "?? app/new_rule.py" in gate.engine_tree_dirty()        # an untracked engine file counts too
