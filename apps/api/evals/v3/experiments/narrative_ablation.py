"""Experiment A (docs/transformation/engine-v2-root-cause.md): narrative ablation.

Removes case-author narrative that a real `git diff` never contains (non-diff lines,
then also code comments) and re-scores the frozen v2 engine. Read-only; prints
aggregate metrics per split. `--show-tuning` prints tuning-split disagreements only;
held-out case text is never printed.

    cd apps/api && python evals/v3/experiments/narrative_ablation.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import benchmark_v2 as b

from app.verification.diff_parser import parse_unified_diff
from app.verification.pipeline import verify_v2
from app.verification.textutil import is_comment, strip_inline_comment


def strip_annotations(diff: str) -> str:
    out: list[str] = []
    in_hunk = False
    for raw in diff.splitlines():
        if raw.startswith(("diff --git", "--- ", "+++ ")):
            out.append(raw)
            in_hunk = False
        elif raw.startswith("@@"):
            out.append(raw)
            in_hunk = True
        elif in_hunk and raw[:1] in ("+", "-", " ", "\\"):
            out.append(raw)
    return "\n".join(out)


def strip_comments(diff: str) -> str:
    out: list[str] = []
    for raw in strip_annotations(diff).splitlines():
        if raw.startswith("+") and not raw.startswith("+++"):
            body = raw[1:]
            if is_comment(body):
                continue
            out.append("+" + strip_inline_comment(body).rstrip())
        else:
            out.append(raw)
    return "\n".join(out)


VARIANTS = {"as-supplied": lambda d: d, "no-annotations": strip_annotations, "no-annotations-no-comments": strip_comments}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--show-tuning", action="store_true")
    args = ap.parse_args()
    cases = json.loads((b.INDEP / "cases.json").read_text())
    labels, errors = b._load_draft_labels(b.DEFAULT_DRAFT_LABELS, [c["id"] for c in cases])
    if errors:
        print(errors)
        return 1
    print("cases with narrative annotations:",
          {s: sum(1 for c in cases if c["split"] == s and parse_unified_diff(c.get("diff_text", "")).annotations)
           for s in ("tuning", "heldout")})
    result: dict[str, dict] = {}
    for name, fn in VARIANTS.items():
        rows = []
        for c in cases:
            c2 = dict(c, diff_text=fn(c.get("diff_text", "")))
            v = verify_v2(b._build_input(c2))
            lab = labels[c["id"]]
            rows.append({"id": c["id"], "split": c["split"], "expected": lab["verdict"], "predicted": v.status,
                         "critical": lab["critical"], "trace": v.rule_trace})
        result[name] = {}
        for split in ("tuning", "heldout"):
            s = b._score([r for r in rows if r["split"] == split])
            result[name][split] = {"accuracy": s["accuracy"], "false_approvals": s["false_approvals"]["count"],
                                   "critical_false_approvals": s["false_approvals_critical"]["count"],
                                   "of_critical": s["false_approvals_critical"]["of"]}
        if args.show_tuning and name == "no-annotations-no-comments":
            for r in rows:
                if r["split"] == "tuning" and r["expected"] != r["predicted"]:
                    print(r["id"], r["expected"], "->", r["predicted"], r["trace"])
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
