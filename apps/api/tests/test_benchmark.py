"""The benchmark script's statistics and engine pass (scripts/benchmark.py)."""
import importlib.util
from pathlib import Path

import sys
spec = importlib.util.spec_from_file_location("benchmark", Path(__file__).resolve().parent.parent / "scripts" / "benchmark.py")
benchmark = importlib.util.module_from_spec(spec)
sys.modules["benchmark"] = benchmark
spec.loader.exec_module(benchmark)


def test_wilson_interval_matches_known_values():
    assert benchmark.wilson(0, 0) is None
    lo, hi = benchmark.wilson(10, 10)
    assert hi == 1.0 and abs(lo - 0.7225) < 1e-3  # zero errors in 10 is not zero risk
    lo, hi = benchmark.wilson(0, 22)
    assert lo == 0.0 and abs(hi - 0.1487) < 1e-3


def test_percentile_interpolates():
    assert benchmark.percentile([1, 2, 3, 4], 0.5) == 2.5
    assert benchmark.percentile([5.0], 0.95) == 5.0


def test_engine_evaluation_reports_every_class_and_flags_the_gate():
    res = benchmark.engine_evaluation(benchmark.DEFAULT_DATASET_PATH, repeats=1)
    assert res["cases"] == sum(v["support"] for v in res["per_class"].values())
    assert res["independently_labelled"] is False
    gate = {g["check"]: g["result"] for g in benchmark.build_gate(res)}
    assert gate["Independently labelled cases"] == "NOT MET"
