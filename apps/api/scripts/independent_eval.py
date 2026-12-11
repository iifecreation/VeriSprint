"""Read and check the human labels for evals/independent (see LABELLING_GUIDE.md).

    python scripts/independent_eval.py status

Final label per case: reviewers A and B agree -> that label; they disagree ->
labels/resolved.csv must hold the agreed one (else the case is "disputed" and
not scored); only one reviewer has labelled -> that label, counted as
single-reviewer.
"""
from __future__ import annotations

import csv
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "evals" / "independent"
VERDICTS = {"verified", "partial", "contradicted", "missing", "inconclusive", "unverifiable"}


@dataclass
class Labels:
    final: dict[str, dict] = field(default_factory=dict)  # case_id -> {verdict, critical, source}
    disputed: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)


def _read(path: Path, ids: set[str], errors: list[str]) -> dict[str, dict]:
    if not path.exists():
        return {}
    out = {}
    with path.open(newline="") as fh:
        for n, row in enumerate(csv.DictReader(fh), start=2):
            cid = (row.get("case_id") or "").strip()
            verdict = (row.get("verdict") or "").strip().lower()
            crit = (row.get("critical") or "").strip().lower()
            if not verdict:
                continue
            if cid not in ids:
                errors.append(f"{path.name}:{n}: unknown case_id {cid!r}")
            elif verdict not in VERDICTS:
                errors.append(f"{path.name}:{n}: {cid}: verdict {verdict!r} is not one of {sorted(VERDICTS)}")
            elif crit not in ("y", "n"):
                errors.append(f"{path.name}:{n}: {cid}: critical must be y or n")
            elif cid in out:
                errors.append(f"{path.name}:{n}: {cid} appears twice")
            else:
                out[cid] = {"verdict": verdict, "critical": crit == "y"}
    return out


def load_cases(directory: Path = DIR) -> list[dict]:
    return json.loads((directory / "cases.json").read_text())


def load_labels(directory: Path = DIR) -> Labels:
    ids = {c["id"] for c in load_cases(directory)}
    res = Labels()
    a = _read(directory / "labels" / "reviewer_a.csv", ids, res.errors)
    b = _read(directory / "labels" / "reviewer_b.csv", ids, res.errors)
    resolved = _read(directory / "labels" / "resolved.csv", ids, res.errors)
    for cid in sorted(ids):
        la, lb = a.get(cid), b.get(cid)
        if la and lb:
            if la["verdict"] == lb["verdict"]:
                res.final[cid] = {**la, "critical": la["critical"] or lb["critical"], "source": "agreed"}
            elif cid in resolved:
                res.final[cid] = {**resolved[cid], "source": "resolved"}
            else:
                res.disputed.append(cid)
        elif la or lb:
            res.final[cid] = {**(la or lb), "source": "single"}  # type: ignore[dict-item]
    res.counts = {"cases": len(ids), "reviewer_a": len(a), "reviewer_b": len(b), "resolved": len(resolved),
                  "final": len(res.final), "two_reviewer": sum(1 for v in res.final.values() if v["source"] != "single"),
                  "disputed": len(res.disputed)}
    return res


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] != "status":
        print(__doc__)
        return 2
    labels = load_labels()
    c = labels.counts
    print(f"{c['final']}/{c['cases']} cases labelled ({c['two_reviewer']} by two reviewers, "
          f"{c['final'] - c['two_reviewer']} by one); reviewer A {c['reviewer_a']}, reviewer B {c['reviewer_b']}; "
          f"{c['disputed']} disputed without a resolution")
    if labels.disputed:
        print("Disputed: " + ", ".join(labels.disputed))
    for e in labels.errors:
        print("ERROR " + e)
    return 1 if labels.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
