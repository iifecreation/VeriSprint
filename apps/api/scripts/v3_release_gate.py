"""Blind-holdout release gate for engine v3 (protocol v3-holdout-1, see evals/v3/holdout/README.md).

    python scripts/v3_release_gate.py status
    python scripts/v3_release_gate.py predict    # reads cases.json only; refuses if labels are sealed
    python scripts/v3_release_gate.py seal       # records label hashes; refuses without predictions
    python scripts/v3_release_gate.py audit-sheet  # after seal: cited lines for reviewers, engine labels hidden
    python scripts/v3_release_gate.py seal-audit   # records the hash of the completed citation audit
    python scripts/v3_release_gate.py score      # checks hashes, scores, prints PASS/FAIL per gate

The engine never sees labels: `predict` runs before `seal`, reads no label file, and stores the
engine commit and a hash of the predictions so `score` can detect tampering or re-runs.

Independence controls (Phase 7, ADR-0012):
  * `predict` refuses unless the manifest names a frozen engine commit, HEAD is that commit, and no engine file has
    uncommitted changes; it records the engine's code digest and appends every run to `prediction_runs.jsonl`.
    `score` fails `single_engine_commit` if the holdout was ever predicted with a different engine.
  * `seal` refuses until both reviewers and the adjudicator are named and have attested that they labelled without
    AI assistance and did not work on the engine; `score` validates the manifest against its schema.
  * `check-labels` reports identical substantive notes from the two reviewers on the same case as a problem.
  * `score` gates repository separation on the scored set (repositories, languages, largest repository's share)
    and reports the evidence level behind every `verified` and the results per repository.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
HOLD = ROOT / "evals" / "v3" / "holdout"
LABELS = HOLD / "labels"
VERDICTS = {"verified", "partial", "contradicted", "missing", "inconclusive", "unverifiable", "blocked"}

GATES = {
    "min_cases": 150,
    "min_verified_labels": 40,
    # 0 false approvals in n critical negatives gives a 95% Wilson upper bound of 3.84/(n+3.84):
    # n=73 is the minimum that can reach 5%; 80 leaves room for a few cases to be disputed or dropped.
    "min_critical_negative_labels": 80,
    "max_critical_false_approvals": 0,
    "max_critical_fa_upper95": 0.05,
    "max_false_approval_rate": 0.02,
    "max_false_approval_upper95": 0.05,
    "min_verified_precision": 0.95,
    # Without a recall floor an engine passes every other gate by never verifying anything.
    "min_verified_recall": 0.80,
    "min_citation_validity": 0.99,
    "min_kappa": 0.6,
    # Of the criteria the engine called satisfied in cases it verified, the share whose cited lines a human reviewer
    # judged to show the criterion implemented (citation audit). Citation validity alone is not support.
    "min_verified_evidence_relevance": 0.95,
    # Cases from one repository are not independent of each other: a set dominated by one repository measures that
    # repository. The README requires >= 5 repositories and >= 3 languages; no repository may exceed 40% of cases.
    "min_repositories": 5,
    "min_languages": 3,
    "max_repository_share": 0.40,
}
RUNS = "prediction_runs.jsonl"
ROLES = ("reviewer_a", "reviewer_b", "adjudicator")
# Paths whose uncommitted changes would make predictions come from code that is not the frozen commit.
ENGINE_PATHS = ("app", "scripts/v3_release_gate.py", "scripts/benchmark_v3.py", "pyproject.toml")
_MIN_COPIED_NOTE = 40
AUDIT = LABELS / "citation_audit.csv"
AUDIT_FIELDS = ["case_id", "criterion_index", "criterion", "row", "path", "line", "snippet", "answer", "notes"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wilson_upper(k: int, n: int, z: float = 1.96) -> float:
    if n == 0:
        return 1.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return min(1.0, centre + half)


def _read_labels(path: Path, *, strict: bool = True) -> dict[str, dict]:
    if not path.exists():
        return {}
    out = {}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            v = (row.get("verdict") or "").strip().lower()
            if v:
                if v not in VERDICTS:
                    if not strict:          # `check-labels` lists every problem instead of stopping at the first
                        continue
                    raise SystemExit(f"{path.name}: bad verdict {v!r} for {row['case_id']}")
                out[row["case_id"]] = {"verdict": v, "critical": (row.get("critical") or "").strip().lower() == "y"}
    return out


def kappa(a: dict[str, dict], b: dict[str, dict]) -> float | None:
    ids = sorted(set(a) & set(b))
    if not ids:
        return None
    po = sum(a[i]["verdict"] == b[i]["verdict"] for i in ids) / len(ids)
    cats = VERDICTS
    pe = sum((sum(a[i]["verdict"] == c for i in ids) / len(ids)) * (sum(b[i]["verdict"] == c for i in ids) / len(ids))
             for c in cats)
    return round((po - pe) / (1 - pe), 4) if pe < 1 else 1.0


REVIEWERS = ("reviewer_a", "reviewer_b")
LABEL_FIELDS = ["case_id", "verdict", "critical", "notes"]


def case_ids() -> list[str]:
    p = HOLD / "cases.json"
    return [c["id"] for c in json.loads(p.read_text())] if p.exists() else []


def label_problems(path: Path, ids: list[str], *, require_all: bool) -> list[str]:
    """Everything wrong with one label file. `_read_labels` alone would let a repeated row overwrite the first."""
    if not path.exists():
        return [f"{path.name}: missing"]
    problems: list[str] = []
    seen: set[str] = set()
    known = set(ids)
    with path.open(newline="") as fh:
        reader = csv.DictReader(fh)
        if [f.strip() for f in reader.fieldnames or []][:3] != LABEL_FIELDS[:3]:
            return [f"{path.name}: header must start with case_id,verdict,critical"]
        for n, row in enumerate(reader, start=2):
            cid = (row.get("case_id") or "").strip()
            verdict = (row.get("verdict") or "").strip().lower()
            crit = (row.get("critical") or "").strip().lower()
            if not cid:
                problems.append(f"{path.name}:{n}: empty case_id")
                continue
            if cid in seen:
                problems.append(f"{path.name}:{n}: {cid} labelled twice")
            seen.add(cid)
            if known and cid not in known:
                problems.append(f"{path.name}:{n}: {cid} is not in cases.json")
            if verdict not in VERDICTS:
                problems.append(f"{path.name}:{n}: {cid} verdict {verdict!r} is not one of {sorted(VERDICTS)}")
            if crit not in ("y", "n"):
                problems.append(f"{path.name}:{n}: {cid} critical must be y or n, got {crit!r}")
    if require_all:
        missing = [i for i in ids if i not in seen]
        if missing:
            problems.append(f"{path.name}: {len(missing)} case(s) unlabelled, e.g. {missing[:5]}")
    return problems


def kappa_critical(a: dict[str, dict], b: dict[str, dict]) -> float | None:
    ids = sorted(set(a) & set(b))
    if not ids:
        return None
    po = sum(a[i]["critical"] == b[i]["critical"] for i in ids) / len(ids)
    pa, pb = (sum(x[i]["critical"] for i in ids) / len(ids) for x in (a, b))
    pe = pa * pb + (1 - pa) * (1 - pb)
    return round((po - pe) / (1 - pe), 4) if pe < 1 else 1.0


def label_report() -> dict:
    ids = case_ids()
    problems: list[str] = []
    if not ids:
        problems.append("cases.json is missing or empty: there is nothing to label yet")
    for r in REVIEWERS:
        problems += label_problems(LABELS / f"{r}.csv", ids, require_all=True)
    if (LABELS / "resolved.csv").exists():
        problems += label_problems(LABELS / "resolved.csv", ids, require_all=False)
    a, b = (_read_labels(LABELS / f"{r}.csv", strict=False) for r in REVIEWERS)
    problems += copied_notes(*(_notes(LABELS / f"{r}.csv") for r in REVIEWERS))
    if problems:     # labels with invalid rows cannot be combined; report the problems and what can be measured
        return {"cases": len(ids), "problems": problems, "kappa_verdict": kappa(a, b),
                "kappa_critical": kappa_critical(a, b), "disagreements": sum(1 for i in set(a) & set(b) if a[i] != b[i]),
                "unresolved": [], "unlabelled": []}
    final, disputed, k = final_labels()
    unlabelled = [i for i in ids if i not in final and i not in disputed]
    return {"cases": len(ids), "problems": problems, "kappa_verdict": k, "kappa_critical": kappa_critical(a, b),
            "disagreements": sum(1 for i in set(a) & set(b) if a[i] != b[i]), "unresolved": disputed,
            "unlabelled": unlabelled}


def cmd_check_labels() -> int:
    rep = label_report()
    for p in rep["problems"]:
        print("PROBLEM ", p)
    print(json.dumps({k: (v if not isinstance(v, list) else len(v)) for k, v in rep.items() if k != "problems"},
                     indent=2))
    ok = not rep["problems"] and not rep["unresolved"] and not rep["unlabelled"]
    print("labels ready to seal" if ok else "labels NOT ready to seal")
    return 0 if ok else 1


def _order(ids: list[str], reviewer: str) -> list[str]:
    """A different, reproducible case order per reviewer, so neither labels in the curator's (possibly telling) order."""
    return sorted(ids, key=lambda i: hashlib.sha256(f"{reviewer}:{i}".encode()).hexdigest())


def cmd_packets() -> int:
    """Per-reviewer packets: requirement and where to look, nothing the engine produced, nothing another reviewer wrote."""
    if not (HOLD / "cases.json").exists():
        raise SystemExit("no cases.json yet")
    cases = {c["id"]: c for c in json.loads((HOLD / "cases.json").read_text())}
    out = LABELS / "packets"
    out.mkdir(exist_ok=True)
    for r in REVIEWERS:
        order = _order(list(cases), r)
        lines = [f"# Holdout labelling packet: {r}", "",
                 ("Label each case alone, following evals/independent/LABELLING_GUIDE.md. Check out the repository at "
                  "`head`, read and run it. Record `case_id,verdict,critical,notes` in your CSV (template beside this "
                  "file, in this order). `critical` is y when the requirement touches auth, access control, money, "
                  "secrets or personal data."), ""]
        for i in order:
            c = cases[i]
            req = c["requirement"]
            lines += [f"## {i}", "", f"- repository: `{c.get('repository')}`",
                      f"- base: `{c.get('base')}`", f"- head: `{c.get('head')}`",
                      f"- compare: `git diff {c.get('base')}..{c.get('head')}`", "",
                      f"**{req['title']}**", "", req.get("description") or "", ""]
            lines += [f"{n}. {ac}" for n, ac in enumerate(req.get("acceptance_criteria") or [], start=1)] + [""]
        (out / f"{r}.md").write_text("\n".join(lines) + "\n")
        with (out / f"{r}_template.csv").open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(LABEL_FIELDS)
            w.writerows([[i, "", "", ""] for i in order])
    print(f"wrote packets for {len(cases)} cases to {out}")
    return 0


def cmd_adjudication_sheet() -> int:
    """The cases the two reviewers labelled differently, for a third person to resolve into resolved.csv."""
    a, b = (_read_labels(LABELS / f"{r}.csv") for r in REVIEWERS)
    notes = {r: _notes(LABELS / f"{r}.csv") for r in REVIEWERS}
    rows = [[i, a[i]["verdict"], "y" if a[i]["critical"] else "n", notes["reviewer_a"].get(i, ""),
             b[i]["verdict"], "y" if b[i]["critical"] else "n", notes["reviewer_b"].get(i, ""), "", "", ""]
            for i in sorted(set(a) & set(b)) if a[i] != b[i]]
    with (LABELS / "adjudication.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["case_id", "a_verdict", "a_critical", "a_notes", "b_verdict", "b_critical", "b_notes",
                    "verdict", "critical", "notes"])
        w.writerows(rows)
    print(f"{len(rows)} disagreement(s) written to {LABELS / 'adjudication.csv'}; copy the resolved "
          "case_id,verdict,critical,notes into resolved.csv")
    return 0


def copied_notes(a: dict[str, str], b: dict[str, str]) -> list[str]:
    """Two independent reviewers do not write the same sentence about a case. Identical substantive notes mean the
    labels were shared, copied or generated from one source: the case must be relabelled independently."""
    def norm(s: str) -> str:
        return " ".join(s.lower().split())
    same = sorted(cid for cid in set(a) & set(b) if len(norm(a[cid])) >= _MIN_COPIED_NOTE and norm(a[cid]) == norm(b[cid]))
    return [f"reviewer_a and reviewer_b wrote identical notes for {cid}: labels must be independent" for cid in same]


def _notes(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    with path.open(newline="") as fh:
        return {r["case_id"]: (r.get("notes") or "") for r in csv.DictReader(fh) if r.get("case_id")}


def final_labels() -> tuple[dict[str, dict], list[str], float | None]:
    a, b, r = (_read_labels(LABELS / n) for n in ("reviewer_a.csv", "reviewer_b.csv", "resolved.csv"))
    final, disputed = {}, []
    for cid in set(a) | set(b):
        if cid in a and cid in b and a[cid] == b[cid]:
            final[cid] = a[cid]
        elif cid in r:
            final[cid] = r[cid]
        else:
            disputed.append(cid)   # single-reviewer or unresolved: not scored
    return final, sorted(disputed), kappa(a, b)


def attestation_problems(m: dict) -> list[str]:
    people = m.get("reviewers") or {}
    problems = []
    for role in ROLES:
        p = people.get(role) or {}
        if not str(p.get("id") or "").strip():
            problems.append(f"manifest.reviewers.{role}.id is missing")
        for flag in ("labelled_without_ai_assistance", "not_an_engine_developer"):
            if p.get(flag) is not True:
                problems.append(f"manifest.reviewers.{role}.{flag} is not attested")
    ids = [str((people.get(r) or {}).get("id") or "").strip().lower() for r in ROLES]
    if all(ids) and len(set(ids)) < len(ids):
        problems.append("reviewer_a, reviewer_b and the adjudicator must be three different people")
    return problems


def manifest_problems(m: dict) -> list[str]:
    import jsonschema
    schema = json.loads((Path(__file__).resolve().parent.parent / "evals" / "v3" / "holdout" /
                         "manifest.schema.json").read_text())
    return [f"{'/'.join(str(x) for x in e.absolute_path) or '(root)'}: {e.message}"
            for e in sorted(jsonschema.Draft202012Validator(schema).iter_errors(m), key=lambda e: list(e.path))]


def _git_out(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def engine_tree_dirty() -> list[str]:
    out = subprocess.check_output(["git", "status", "--porcelain", "--", *ENGINE_PATHS], cwd=ROOT, text=True)
    return [ln for ln in out.splitlines() if ln.strip()]      # keep the status columns: " M x" vs "M  x"


def _manifest() -> dict:
    p = HOLD / "manifest.json"
    return json.loads(p.read_text()) if p.exists() else {}


def cmd_status() -> int:
    cases = HOLD / "cases.json"
    m = _manifest()
    print(json.dumps({"cases": cases.exists(), "manifest": bool(m), "predictions": (HOLD / "predictions.json").exists(),
                      "sealed": bool(m.get("sealed_labels"))}, indent=2))
    return 0


def _bench():
    import importlib.util
    spec = importlib.util.spec_from_file_location("benchmark_v3", ROOT / "scripts" / "benchmark_v3.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def _predict() -> int:
    bench = _bench()
    from app.verification.v3 import ENGINE_VERSION
    from app.verification.v3.pipeline import EngineOptions, verify
    cases = json.loads((HOLD / "cases.json").read_text())
    from app.verification.v3.integrity import canonical, engine_code_digest, sha256_hex
    frozen = _manifest().get("engine_commit_frozen")
    rev = _git_out("rev-parse", "HEAD")
    if not frozen:
        raise SystemExit("freeze the engine first: set engine_commit_frozen in manifest.json")
    if rev != frozen:
        raise SystemExit(f"HEAD {rev[:10]} is not the frozen engine commit {frozen[:10]}")
    dirty = engine_tree_dirty()
    if dirty:
        raise SystemExit(f"engine files have uncommitted changes, so predictions would not come from the frozen "
                         f"commit: {dirty[:5]}")
    preds, cit_ok, cit_total, sat, sat_sup, unsafe = {}, 0, 0, 0, 0, []
    detail: dict[str, dict] = {}
    evidence: list[dict] = []
    for c in cases:
        bundle = bench.dev_bundle(c)
        v = verify(bundle, EngineOptions())
        ok, total = bench.recheck_citations(bundle, v)
        cit_ok += ok
        cit_total += total
        for cr in v.criteria:
            if cr.status == "satisfied":
                sat += 1
                sat_sup += any(x.entailment == "supports" and x.valid for x in cr.citations)
                evidence.append({
                    "case_id": c["id"], "criterion_index": cr.obligation.index, "criterion": cr.obligation.text,
                    "engine_relevance": cr.evidence_relevance,
                    "lines": [{"path": x.path, "line": x.line_start, "snippet": x.snippet[:200],
                               "role": x.role, "engine_relevance": x.relevance}
                              for x in cr.citations if x.valid and x.role in ("implementation", "test")]})
        preds[c["id"]] = v.status
        detail[c["id"]] = {"status": v.status, "evidence_level": v.evidence_level,
                           "inputs_sha256": sha256_hex(canonical(v.inputs))}
    faults = bench.fault_injection(cases[:40], bench.dev_bundle)
    unsafe = faults["verified_under_fault"]
    code = engine_code_digest()
    out = {"engine_version": ENGINE_VERSION, "engine_commit": rev, "engine_code_digest": code,
           "created_at": datetime.now(UTC).isoformat(), "predictions": preds, "detail": detail,
           "citations": [cit_ok, cit_total], "satisfied_supported": [sat_sup, sat],
           "verified_under_fault": unsafe, "evidence": evidence}
    data = json.dumps(out, indent=2) + "\n"
    (HOLD / "predictions.json").write_text(data)
    with (HOLD / RUNS).open("a") as fh:      # every run is kept: re-predicting with another engine is visible
        fh.write(json.dumps({"created_at": out["created_at"], "engine_commit": rev, "engine_code_digest": code,
                             "predictions_sha256": hashlib.sha256(data.encode()).hexdigest()}) + "\n")
    print(f"wrote predictions for {len(preds)} cases at engine commit {rev[:10]}")
    return 0


def cmd_seal() -> int:
    if not (HOLD / "predictions.json").exists():
        raise SystemExit("run `predict` first: labels are sealed only after predictions exist")
    m = _manifest()
    if m.get("sealed_labels"):
        raise SystemExit("already sealed")
    who = attestation_problems(m)
    if who:
        raise SystemExit("reviewers have not attested independence: " + "; ".join(who))
    rep = label_report()
    if rep["problems"] or rep["unresolved"] or rep["unlabelled"]:
        raise SystemExit("labels are not ready to seal: run `check-labels` "
                         f"({len(rep['problems'])} problem(s), {len(rep['unresolved'])} unresolved, "
                         f"{len(rep['unlabelled'])} unlabelled)")
    m["sealed_labels"] = {f"{n}_sha256": sha256(LABELS / f"{n}.csv") for n in ("reviewer_a", "reviewer_b", "resolved")}
    m["sealed_labels"]["sealed_at"] = datetime.now(UTC).isoformat()
    m["predictions_sha256"] = sha256(HOLD / "predictions.json")
    (HOLD / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
    print("sealed")
    return 0


def cmd_audit_sheet() -> int:
    """Write the citation-audit sheet. Only after the verdict labels are sealed, so the reviewers' verdicts stay blind
    to the engine's output; the engine's own relevance labels are left out so they cannot anchor the audit."""
    m = _manifest()
    if not m.get("sealed_labels"):
        raise SystemExit("seal the verdict labels first: the audit shows engine output to reviewers")
    pred = json.loads((HOLD / "predictions.json").read_text())
    rows = audit_rows(pred)
    out = LABELS / "citation_audit_template.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=AUDIT_FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {out}; a reviewer fills `answer` (yes/no) and saves it as {AUDIT.name}")
    return 0


def audit_rows(pred: dict) -> list[dict]:
    """One `criterion` row per satisfied criterion in a verified case (does the cited evidence, taken together, show
    the criterion implemented?), then one `line` row per cited line (does this line help show it?)."""
    verified = {k for k, v in pred["predictions"].items() if v == "verified"}
    rows: list[dict] = []
    for e in sorted(pred.get("evidence", []), key=lambda e: hashlib.sha256(
            f"{e['case_id']}:{e['criterion_index']}".encode()).hexdigest()):
        if e["case_id"] not in verified:
            continue
        base = {"case_id": e["case_id"], "criterion_index": e["criterion_index"], "criterion": e["criterion"]}
        rows.append({**base, "row": "criterion", "path": "", "line": "", "snippet": "", "answer": "", "notes": ""})
        for ln in e["lines"]:
            rows.append({**base, "row": "line", "path": ln["path"], "line": ln["line"], "snippet": ln["snippet"],
                         "answer": "", "notes": ""})
    return rows


def cmd_seal_audit() -> int:
    m = _manifest()
    if not AUDIT.exists():
        raise SystemExit(f"no {AUDIT.name} yet")
    m["sealed_audit_sha256"] = sha256(AUDIT)
    (HOLD / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
    print("audit sealed")
    return 0


def read_audit(path: Path) -> list[dict]:
    with path.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        a = r.get("answer", "").strip().lower()
        if a not in ("yes", "no"):
            raise SystemExit(f"{path.name}: answer must be yes or no ({r.get('case_id')}, {r.get('path')})")
    return rows


def score_audit(pred: dict, audit: list[dict] | None) -> dict:
    """Engine relevance vs a human reviewer. Gate: criterion level, verified cases. Diagnostic: line-level agreement."""
    if audit is None:
        return {"verified_evidence_relevance": ("no citation audit", False)}
    human_c = {(r["case_id"], int(r["criterion_index"])): r["answer"].strip().lower() == "yes"
               for r in audit if r["row"] == "criterion"}
    human_l = {(r["case_id"], int(r["criterion_index"]), r["path"], int(r["line"])): r["answer"].strip().lower() == "yes"
               for r in audit if r["row"] == "line"}
    verified = {k for k, v in pred["predictions"].items() if v == "verified"}
    expected = [(e["case_id"], e["criterion_index"]) for e in pred.get("evidence", []) if e["case_id"] in verified]
    missing = [k for k in expected if k not in human_c]
    yes = sum(human_c.get(k, False) for k in expected)
    rate = yes / len(expected) if expected else None
    tp = fp = fn = 0
    for e in pred.get("evidence", []):
        for ln in e["lines"]:
            if ln["role"] != "implementation":
                continue
            h = human_l.get((e["case_id"], e["criterion_index"], ln["path"], ln["line"]))
            if h is None:
                continue
            eng = ln["engine_relevance"] == "relevant"
            tp += eng and h
            fp += eng and not h
            fn += (not eng) and h
    return {
        "verified_evidence_relevance": (
            f"{yes}/{len(expected)}" + (f" ({len(missing)} unaudited)" if missing else ""),
            not missing and rate is not None and rate >= GATES["min_verified_evidence_relevance"]),
        # Diagnostic only: how the line-level relevance labels compare with the reviewer.
        "line_relevance_precision_diag": (round(tp / (tp + fp), 4) if tp + fp else None, True),
        "line_relevance_recall_diag": (round(tp / (tp + fn), 4) if tp + fn else None, True),
    }


def evaluate(preds: dict[str, str], labels: dict[str, dict], extra: dict) -> dict:
    ids = [i for i in preds if i in labels]
    nv = [i for i in ids if labels[i]["verdict"] != "verified"]
    crit_nv = [i for i in nv if labels[i]["critical"]]
    fa = [i for i in nv if preds[i] == "verified"]
    fa_crit = [i for i in crit_nv if preds[i] == "verified"]
    pred_v = [i for i in ids if preds[i] == "verified"]
    tp_v = [i for i in pred_v if labels[i]["verdict"] == "verified"]
    pos = [i for i in ids if labels[i]["verdict"] == "verified"]
    cit_ok, cit_total = extra.get("citations", [0, 0])
    sat_sup, sat = extra.get("satisfied_supported", [0, 0])
    results = {
        "cases_scored": (len(ids), len(ids) >= GATES["min_cases"]),
        "verified_labels": (sum(labels[i]["verdict"] == "verified" for i in ids),
                            sum(labels[i]["verdict"] == "verified" for i in ids) >= GATES["min_verified_labels"]),
        "critical_negative_labels": (len(crit_nv), len(crit_nv) >= GATES["min_critical_negative_labels"]),
        "critical_false_approvals": (len(fa_crit), len(fa_crit) <= GATES["max_critical_false_approvals"]),
        "critical_fa_upper95": (round(wilson_upper(len(fa_crit), len(crit_nv)), 4),
                                wilson_upper(len(fa_crit), len(crit_nv)) <= GATES["max_critical_fa_upper95"]),
        "false_approval_rate": (round(len(fa) / len(nv), 4) if nv else None,
                                bool(nv) and len(fa) / len(nv) <= GATES["max_false_approval_rate"]),
        "false_approval_upper95": (round(wilson_upper(len(fa), len(nv)), 4),
                                   wilson_upper(len(fa), len(nv)) <= GATES["max_false_approval_upper95"]),
        "verified_precision": (round(len(tp_v) / len(pred_v), 4) if pred_v else None,
                               bool(pred_v) and len(tp_v) / len(pred_v) >= GATES["min_verified_precision"]),
        "verified_recall": (round(len(tp_v) / len(pos), 4) if pos else None,
                            bool(pos) and len(tp_v) / len(pos) >= GATES["min_verified_recall"]),
        "citation_validity": (round(cit_ok / cit_total, 4) if cit_total else None,
                              bool(cit_total) and cit_ok / cit_total >= GATES["min_citation_validity"]),
        "satisfied_supported": (f"{sat_sup}/{sat}", sat_sup == sat),
        "verified_under_fault": (len(extra.get("verified_under_fault", [])), not extra.get("verified_under_fault")),
    }
    return {"gates": results, "passed": all(ok for _, ok in results.values())}


def _case_repos() -> dict[str, str]:
    p = HOLD / "cases.json"
    return {c["id"]: c.get("repository") or "?" for c in json.loads(p.read_text())} if p.exists() else {}


def independence_gates(m: dict, pred: dict, labels: dict[str, dict]) -> dict:
    out: dict[str, tuple] = {}
    errs = manifest_problems(m) + attestation_problems(m)
    out["manifest_valid"] = ("ok" if not errs else f"{len(errs)} problem(s), e.g. {errs[0]}", not errs)
    runs = []
    if (HOLD / RUNS).exists():
        runs = [json.loads(ln) for ln in (HOLD / RUNS).read_text().splitlines() if ln.strip()]
    engines = {(r.get("engine_commit"), r.get("engine_code_digest")) for r in runs}
    same = bool(runs) and engines == {(m.get("engine_commit_frozen"), pred.get("engine_code_digest"))}
    out["single_engine_commit"] = (f"{len(runs)} prediction run(s), {len(engines)} engine version(s)", same)
    repos = _case_repos()
    scored = [i for i in pred["predictions"] if i in labels]
    counts: dict[str, int] = {}
    for i in scored:
        counts[repos.get(i, "?")] = counts.get(repos.get(i, "?"), 0) + 1
    langs = {r.get("id"): r.get("language") for r in m.get("repositories") or [] if isinstance(r, dict)}
    languages = {langs.get(r) for r in counts if langs.get(r) and langs.get(r) != "unknown"}
    share = max(counts.values()) / len(scored) if scored else 1.0
    out["repositories_scored"] = (len(counts), len(counts) >= GATES["min_repositories"])
    out["languages_scored"] = (len(languages), len(languages) >= GATES["min_languages"])
    out["max_repository_share"] = (round(share, 4), share <= GATES["max_repository_share"])
    return out


def breakdown(pred: dict, labels: dict[str, dict]) -> list[str]:
    """Not gates: what backs each `verified`, and how each repository fared (a failure concentrated in one
    repository is a different finding from one spread across all)."""
    detail = pred.get("detail") or {}
    levels: dict[str, int] = {}
    for cid, status in pred["predictions"].items():
        if status == "verified":
            lv = (detail.get(cid) or {}).get("evidence_level", "unknown")
            levels[lv] = levels.get(lv, 0) + 1
    lines = [f"REPORT  verified_by_evidence_level: {json.dumps(levels, sort_keys=True)}"]
    repos = _case_repos()
    per: dict[str, list[int]] = {}
    for cid, status in pred["predictions"].items():
        if cid not in labels:
            continue
        row = per.setdefault(repos.get(cid, "?"), [0, 0, 0])
        row[0] += 1
        row[1] += labels[cid]["verdict"] != "verified" and status == "verified"
        row[2] += labels[cid]["verdict"] == "verified" and status == "verified"
    for repo, (n, fa, tp) in sorted(per.items()):
        lines.append(f"REPORT  repository {repo}: {n} case(s), {fa} false approval(s), {tp} correct verified")
    return lines


def cmd_score() -> int:
    m = _manifest()
    sealed = m.get("sealed_labels")
    if not sealed:
        raise SystemExit("labels are not sealed")
    for n in ("reviewer_a", "reviewer_b", "resolved"):
        if sha256(LABELS / f"{n}.csv") != sealed[f"{n}_sha256"]:
            raise SystemExit(f"{n}.csv changed after sealing")
    if sha256(HOLD / "predictions.json") != m.get("predictions_sha256"):
        raise SystemExit("predictions.json changed after sealing")
    pred = json.loads((HOLD / "predictions.json").read_text())
    if not m.get("engine_commit_frozen"):
        raise SystemExit("the engine commit was never frozen: these predictions cannot gate anything")
    if pred["engine_commit"] != m["engine_commit_frozen"]:
        raise SystemExit("predictions were not produced by the frozen engine commit")
    labels, disputed, k = final_labels()
    rep = evaluate(pred["predictions"], labels, pred)
    rep["gates"]["kappa"] = (k, k is not None and k >= GATES["min_kappa"])
    rep["gates"]["disputed_unresolved"] = (len(disputed), not disputed)
    # Every case in cases.json must carry a final label: an unlabelled case would silently leave the scored set.
    unlabelled = [i for i in case_ids() if i not in labels]
    rep["gates"]["every_case_labelled"] = (f"{len(case_ids()) - len(unlabelled)}/{len(case_ids())}", not unlabelled)
    audit = None
    if m.get("sealed_audit_sha256"):
        if sha256(AUDIT) != m["sealed_audit_sha256"]:
            raise SystemExit("citation_audit.csv changed after sealing")
        audit = read_audit(AUDIT)
    rep["gates"].update(score_audit(pred, audit))
    rep["gates"].update(independence_gates(m, pred, labels))
    rep["passed"] = all(ok for _, ok in rep["gates"].values())
    for name, (value, ok) in rep["gates"].items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {value}")
    for line in breakdown(pred, labels):
        print(line)
    print("RELEASE GATE:", "PASSED" if rep["passed"] else "NOT PASSED")
    return 0 if rep["passed"] else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["status", "packets", "check-labels", "adjudication-sheet", "predict", "seal",
                                        "audit-sheet", "seal-audit", "score"])
    args = ap.parse_args()
    if args.command == "predict":
        m = _manifest()
        if m.get("sealed_labels"):
            raise SystemExit("labels are already sealed: predictions must be produced before sealing")
        if not (HOLD / "cases.json").exists():
            raise SystemExit("no evals/v3/holdout/cases.json yet: the blind holdout has not been assembled")
        if m.get("cases_sha256") and m["cases_sha256"] != sha256(HOLD / "cases.json"):
            raise SystemExit("cases.json does not match the manifest hash")
        return _predict()
    return {"status": cmd_status, "packets": cmd_packets, "check-labels": cmd_check_labels,
            "adjudication-sheet": cmd_adjudication_sheet, "seal": cmd_seal, "audit-sheet": cmd_audit_sheet, "seal-audit": cmd_seal_audit,
            "score": cmd_score}[args.command]()


if __name__ == "__main__":
    raise SystemExit(main())
