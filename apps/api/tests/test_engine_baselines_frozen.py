"""The v1 and v2 engines are preserved as reproducible baselines (ADR-0008).

Their per-case predictions on the 100 legacy cases are frozen in
evals/baselines/. Any change to either engine's output fails here; a deliberate
re-freeze needs `python scripts/freeze_baselines.py --write` and an ADR note.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _freeze_module():
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("freeze_baselines", ROOT / "scripts" / "freeze_baselines.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_v1_and_v2_predictions_match_frozen_baseline():
    current = _freeze_module().build()
    for name in ("v1", "v2"):
        frozen = json.loads((ROOT / "evals" / "baselines" / f"{name}-predictions.json").read_text())
        assert frozen == current[name], f"{name} engine output drifted from its frozen baseline"
