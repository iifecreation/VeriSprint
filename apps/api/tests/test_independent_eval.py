"""The independent evaluation set: drafted inputs carry no answers, labels
merge as LABELLING_GUIDE.md says, and the benchmark scores against them."""
import importlib.util
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "evals" / "independent"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


builder = _load("build_independent_cases")
ie = _load("independent_eval")
benchmark = _load("benchmark")


def test_committed_cases_match_the_generator_and_carry_no_answers():
    cases, key = builder.build()
    assert json.loads((DIR / "cases.json").read_text()) == cases  # regenerate with scripts/build_independent_cases.py
    assert len(cases) == 100 and len({c["id"] for c in cases}) == 100
    splits = {c["split"] for c in cases}
    assert splits == {"tuning", "heldout"}
    assert {c["repository"] for c in cases if c["split"] == "heldout"}.isdisjoint(
        {c["repository"] for c in cases if c["split"] == "tuning"})
    text = (DIR / "cases.json").read_text() + (DIR / "worksheet.md").read_text()
    for leak in ("expected_status", "_scenario", "design-key", '"scenario"'):
        assert leak not in text
    assert set(key) == {c["id"] for c in cases}


def _workdir(tmp_path, a_rows, b_rows=(), resolved_rows=()):
    shutil.copy(DIR / "cases.json", tmp_path / "cases.json")
    (tmp_path / "labels").mkdir()
    for name, rows in (("reviewer_a", a_rows), ("reviewer_b", b_rows), ("resolved", resolved_rows)):
        (tmp_path / "labels" / f"{name}.csv").write_text(
            "case_id,verdict,critical,notes\n" + "".join(f"{r}\n" for r in rows))
    return tmp_path


def test_labels_merge_agreement_disputes_resolution_and_errors(tmp_path):
    d = _workdir(tmp_path,
                 a_rows=["IND-001,partial,y,", "IND-002,verified,n,", "IND-003,missing,n,", "IND-004,maybe,n,", "IND-005,missing,n,"],
                 b_rows=["IND-001,partial,n,", "IND-002,contradicted,y,", "IND-003,inconclusive,n,"],
                 resolved_rows=["IND-003,inconclusive,n,agreed after discussion"])
    labels = ie.load_labels(d)
    assert labels.final["IND-001"] == {"verdict": "partial", "critical": True, "source": "agreed"}  # either reviewer's y counts
    assert labels.disputed == ["IND-002"]
    assert labels.final["IND-003"]["source"] == "resolved"
    assert labels.final["IND-005"]["source"] == "single"
    assert any("IND-004" in e and "maybe" in e for e in labels.errors)


def test_benchmark_scores_against_labels_and_counts_critical_heldout_false_approvals(tmp_path):
    cases = json.loads((DIR / "cases.json").read_text())
    heldout = [c["id"] for c in cases if c["split"] == "heldout"]
    # Label every held-out case "missing" and critical: anything the engine calls verified is a critical false approval.
    rows = [f"{cid},missing,y," for cid in heldout]
    d = _workdir(tmp_path, a_rows=rows, b_rows=rows)
    ind = benchmark.independent_evaluation(d)
    assert ind["scored"] == len(heldout) == ind["two_reviewer_scored"]
    h = ind["heldout"]
    approved = sum(v for k, v in h["confusion"].items() if k.endswith("->verified"))
    assert h["false_approvals_critical"]["count"] == approved
    gate = {g["check"]: g["result"] for g in benchmark.build_gate({}, ind)}
    assert gate["Independently labelled cases"] == "NOT MET"  # fewer than 100
    assert gate["False approvals on critical held-out cases"] == ("NOT MET" if approved else "MET (zero observed)")
