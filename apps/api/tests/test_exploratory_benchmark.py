"""The exploratory (AI draft) benchmark must validate its labels and stay out of the release gate."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _mod():
    spec = importlib.util.spec_from_file_location("expl_bench", ROOT / "scripts" / "exploratory_benchmark.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["expl_bench"] = m
    spec.loader.exec_module(m)
    return m


def test_draft_csv_validation_catches_bad_rows(tmp_path):
    m = _mod()
    p = tmp_path / "d.csv"
    p.write_text("case_id,verdict,critical,notes\nA,verified,y,x\nA,partial,n,dup\nB,maybe,n,x\nC,missing,q,x\nZ,missing,n,x\n")
    rows, errors = m.validate(p, ["A", "B", "C", "D"])
    assert set(rows) == {"A"}
    text = "\n".join(errors)
    assert "duplicate A" in text and "bad verdict" in text and "bad critical" in text
    assert "unknown case_id 'Z'" in text and "missing case D" in text


def test_shipped_draft_matches_case_set_and_banner():
    m = _mod()
    import json
    ids = [c["id"] for c in json.loads((ROOT / "evals/independent/cases.json").read_text())]
    rows, errors = m.validate(m.DEFAULT_LABELS, ids)
    assert not errors and len(rows) == 100
    assert "NOT_RELEASE_GATE" in m.BANNER


def test_official_labels_untouched_by_draft_mode():
    # The draft is stored apart from labels/; official reviewer files must not be pre-filled by it.
    import csv
    for f in ("reviewer_a.csv", "reviewer_b.csv", "resolved.csv"):
        p = ROOT / "evals/independent/labels" / f
        rows = list(csv.DictReader(p.open())) if p.exists() else []
        assert all(not (r.get("verdict") or "").strip() for r in rows), f
