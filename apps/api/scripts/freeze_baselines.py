"""Freeze (or check) the v1 and v2 engines' per-case predictions on the 100 legacy cases.

The predictions are a reproducible baseline: `tests/test_engine_baselines_frozen.py`
fails if either engine's output drifts. Labels are never read here.

    python scripts/freeze_baselines.py          # check (exit 1 on drift)
    python scripts/freeze_baselines.py --write  # re-freeze (only with an ADR-recorded reason)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

OUT = ROOT / "evals" / "baselines"
CASES = ROOT / "evals" / "independent" / "cases.json"


def predict_v1(cases: list[dict]) -> dict[str, str]:
    import benchmark as bench  # v1 protocol: derived evidence only, no raw diff

    out = {}
    for case in cases:
        req, commits, evidence, tickets, findings = bench._case_inputs(case)
        out[case["id"]] = bench.verify_requirement_against_evidence(req, commits, evidence, tickets, findings).status
    return out


def predict_v2(cases: list[dict]) -> dict[str, dict]:
    import benchmark_v2 as b2

    from app.verification.pipeline import verify_v2

    out = {}
    for case in cases:
        v = verify_v2(b2._build_input(case))
        out[case["id"]] = {"status": v.status, "rule_trace": v.rule_trace}
    return out


def build() -> dict[str, dict]:
    from app.verification import ENGINE_VERSION as V2

    cases = json.loads(CASES.read_text())
    return {
        "v1": {"engine": "1.0.0 (app.assurance)", "protocol": "v1-derived-evidence", "predictions": predict_v1(cases)},
        "v2": {"engine": V2, "protocol": "v2-e2e-diff", "predictions": predict_v2(cases)},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    current = build()
    drift = 0
    for name, data in current.items():
        path = OUT / f"{name}-predictions.json"
        if args.write:
            OUT.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
            print(f"wrote {path.relative_to(ROOT)}")
            continue
        frozen = json.loads(path.read_text())
        if frozen != data:
            drift += 1
            diff = [k for k in data["predictions"] if data["predictions"][k] != frozen["predictions"].get(k)]
            print(f"DRIFT in {name}: {len(diff)} case(s) changed, e.g. {diff[:5]}")
    return 1 if drift else 0


if __name__ == "__main__":
    raise SystemExit(main())
