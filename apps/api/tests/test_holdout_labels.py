"""Two-reviewer label workflow for the blind holdout: packets, checks, adjudication, seal and coverage."""
from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def gate(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("v3_release_gate_labels", ROOT / "scripts" / "v3_release_gate.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    hold = tmp_path / "holdout"
    (hold / "labels").mkdir(parents=True)
    monkeypatch.setattr(mod, "HOLD", hold)
    monkeypatch.setattr(mod, "LABELS", hold / "labels")
    cases = [{"id": f"H-{i:03d}", "repository": "r", "base": "a" * 40, "head": "b" * 40,
              "requirement": {"title": f"Requirement {i}", "description": "d", "acceptance_criteria": ["one", "two"]},
              "diff_text": "SECRET-DIFF", "claims": ["SECRET-CLAIM"], "snapshot": {"files": {}, "complete": True}}
             for i in range(6)]
    (hold / "cases.json").write_text(json.dumps(cases))
    return mod


def _write(gate, name: str, rows: list[tuple[str, str, str]], notes: str = "") -> None:
    with (gate.LABELS / f"{name}.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["case_id", "verdict", "critical", "notes"])
        w.writerows([[c, v, k, notes] for c, v, k in rows])


IDS = [f"H-{i:03d}" for i in range(6)]
# What the curator records once the three people have attested (test values; real ids are pseudonyms).
PEOPLE = {r: {"id": f"person-{r}", "labelled_without_ai_assistance": True, "not_an_engine_developer": True}
          for r in ("reviewer_a", "reviewer_b", "adjudicator")}


def _attest(gate, people=None) -> None:
    m = json.loads((gate.HOLD / "manifest.json").read_text()) if (gate.HOLD / "manifest.json").exists() else {}
    m["reviewers"] = PEOPLE if people is None else people
    (gate.HOLD / "manifest.json").write_text(json.dumps(m))


def test_packets_give_each_reviewer_a_different_order_and_no_engine_input(gate):
    assert gate.cmd_packets() == 0
    a = (gate.LABELS / "packets" / "reviewer_a.md").read_text()
    b = (gate.LABELS / "packets" / "reviewer_b.md").read_text()
    for text in (a, b):
        assert all(f"## {i}" in text for i in IDS) and "1. one" in text
        assert "SECRET-DIFF" not in text and "SECRET-CLAIM" not in text     # reviewers read the repo, not our bundle
    order = [[r["case_id"] for r in csv.DictReader((gate.LABELS / "packets" / f"{n}_template.csv").open())]
             for n in ("reviewer_a", "reviewer_b")]
    assert sorted(order[0]) == sorted(order[1]) == IDS and order[0] != order[1]


def test_check_finds_duplicates_unknown_ids_bad_values_and_gaps(gate):
    _write(gate, "reviewer_a", [("H-000", "verified", "n"), ("H-000", "partial", "n"), ("H-999", "verified", "n"),
                                ("H-001", "approved", "n"), ("H-002", "partial", "maybe")])
    _write(gate, "reviewer_b", [(i, "partial", "y") for i in IDS])
    problems = "\n".join(gate.label_report()["problems"])
    for expected in ("labelled twice", "not in cases.json", "'approved'", "critical must be y or n", "unlabelled"):
        assert expected in problems
    assert "reviewer_b" not in problems


def test_seal_refuses_until_every_case_is_labelled_by_both_and_disputes_are_resolved(gate):
    (gate.HOLD / "predictions.json").write_text("{}")
    _attest(gate)
    _write(gate, "reviewer_a", [(i, "partial", "y") for i in IDS])
    _write(gate, "reviewer_b", [(i, "partial", "y") for i in IDS[:-1]])
    _write(gate, "resolved", [])
    with pytest.raises(SystemExit, match="not ready to seal"):
        gate.cmd_seal()
    _write(gate, "reviewer_b", [(i, "partial" if i != "H-002" else "verified", "y") for i in IDS])
    with pytest.raises(SystemExit, match="1 unresolved"):
        gate.cmd_seal()
    assert gate.cmd_adjudication_sheet() == 0
    sheet = list(csv.DictReader((gate.LABELS / "adjudication.csv").open()))
    assert [(r["case_id"], r["a_verdict"], r["b_verdict"]) for r in sheet] == [("H-002", "partial", "verified")]
    _write(gate, "resolved", [("H-002", "partial", "y")])
    assert gate.cmd_check_labels() == 0
    assert gate.cmd_seal() == 0
    assert set(json.loads((gate.HOLD / "manifest.json").read_text())["sealed_labels"]) >= {
        "reviewer_a_sha256", "reviewer_b_sha256", "resolved_sha256"}


def test_critical_disagreement_is_a_dispute_and_has_its_own_kappa(gate):
    _write(gate, "reviewer_a", [(i, "partial", "y" if n % 2 else "n") for n, i in enumerate(IDS)])
    _write(gate, "reviewer_b", [(i, "partial", "y") for i in IDS])
    rep = gate.label_report()
    assert rep["disagreements"] == 3 and len(rep["unresolved"]) == 3
    assert rep["kappa_critical"] is not None and rep["kappa_critical"] < 0.6


def test_seal_refuses_without_three_distinct_attested_people(gate):
    (gate.HOLD / "predictions.json").write_text("{}")
    _write(gate, "reviewer_a", [(i, "partial", "y") for i in IDS])
    _write(gate, "reviewer_b", [(i, "partial", "y") for i in IDS])
    _write(gate, "resolved", [])
    with pytest.raises(SystemExit, match="reviewer_a.id is missing"):
        gate.cmd_seal()
    _attest(gate, {**PEOPLE, "reviewer_b": {**PEOPLE["reviewer_b"], "labelled_without_ai_assistance": False}})
    with pytest.raises(SystemExit, match="reviewer_b.labelled_without_ai_assistance is not attested"):
        gate.cmd_seal()
    _attest(gate, {**PEOPLE, "reviewer_b": {**PEOPLE["reviewer_a"]}})
    with pytest.raises(SystemExit, match="three different people"):
        gate.cmd_seal()
    _attest(gate)
    assert gate.cmd_seal() == 0


def test_identical_substantive_notes_from_both_reviewers_block_sealing(gate):
    note = "The refund endpoint checks the role but the check is never wired to the router."
    _write(gate, "reviewer_a", [(i, "partial", "y") for i in IDS], notes=note)
    _write(gate, "reviewer_b", [(i, "partial", "y") for i in IDS], notes="  " + note.upper() + " ")
    problems = gate.label_report()["problems"]
    assert len(problems) == len(IDS) and "identical notes for H-000" in problems[0]
    _write(gate, "reviewer_b", [(i, "partial", "y") for i in IDS], notes="ok")        # short notes are not evidence
    _write(gate, "reviewer_a", [(i, "partial", "y") for i in IDS], notes="ok")
    assert gate.label_report()["problems"] == []


def _complete_manifest() -> dict:
    return {"protocol": "v3-holdout-1", "created_at": "2027-01-15", "curator": "curator role",
            "cases_sha256": "c" * 64, "case_count": 150, "engine_commit_frozen": "a" * 40,
            "repositories": [{"id": f"repo-{i}", "language": lang, "license_ok": True,
                              "never_used_in_development": True}
                             for i, lang in enumerate(["python", "typescript", "php", "go", "java"])],
            "sealed_labels": {"reviewer_a_sha256": "1", "reviewer_b_sha256": "2", "resolved_sha256": "3",
                              "sealed_at": "2027-01-20"},
            "reviewers": PEOPLE}


def test_a_complete_manifest_is_valid_and_each_missing_attestation_is_named(gate):
    m = _complete_manifest()
    assert gate.manifest_problems(m) == [] and gate.attestation_problems(m) == []
    bad = {**m, "repositories": m["repositories"][:4], "reviewers": {**PEOPLE, "adjudicator": {"id": "x"}}}
    problems = " | ".join(gate.manifest_problems(bad))
    assert "repositories" in problems and "labelled_without_ai_assistance" in problems
    assert "engine_commit_frozen" in " ".join(gate.manifest_problems({k: v for k, v in m.items()
                                                                     if k != "engine_commit_frozen"}))


def test_repository_separation_gates_on_the_scored_set(gate):
    m = _complete_manifest()
    cases = [{"id": f"C-{i:03d}", "repository": f"repo-{i % 5}"} for i in range(150)]
    (gate.HOLD / "cases.json").write_text(json.dumps(cases))
    pred = {"predictions": {c["id"]: "partial" for c in cases}, "engine_code_digest": "d" * 64}
    (gate.HOLD / "prediction_runs.jsonl").write_text(json.dumps({"engine_commit": "a" * 40,
                                                                  "engine_code_digest": "d" * 64}) + "\n")
    labels = {c["id"]: {"verdict": "partial", "critical": True} for c in cases}
    g = gate.independence_gates(m, pred, labels)
    assert all(ok for _, ok in g.values()), g
    lopsided = {c["id"]: c for c in cases}
    for i in range(80):                              # 80 + 14 of 150 cases now come from one repository
        lopsided[f"C-{i:03d}"]["repository"] = "repo-0"
    (gate.HOLD / "cases.json").write_text(json.dumps(list(lopsided.values())))
    g = gate.independence_gates(m, pred, labels)
    assert g["max_repository_share"][1] is False and g["repositories_scored"][1] is True
    few_languages = {**m, "repositories": [{**r, "language": "python"} for r in m["repositories"]]}
    assert gate.independence_gates(few_languages, pred, labels)["languages_scored"] == (1, False)


def test_an_empty_holdout_is_never_ready_to_seal(gate):
    (gate.HOLD / "cases.json").write_text("[]")
    _write(gate, "reviewer_a", [])
    _write(gate, "reviewer_b", [])
    assert "nothing to label" in " ".join(gate.label_report()["problems"])
    assert gate.cmd_check_labels() == 1
