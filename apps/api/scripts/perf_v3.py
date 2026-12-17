"""Engine v3 at repository scale: latency, memory and what snapshot selection keeps (NOT_RELEASE_GATE).

    python scripts/perf_v3.py [--sizes 50,500,2000,8000] [--max-files 150] [--out DIR]

Generates synthetic Python repositories with N feature modules laid out as a real service would be:

    config/urls.py                  registers every api view
    api/<mod>_views.py              calls the module's service
    domain/<mod>/services.py        calls helpers
    domain/<mod>/helpers.py
    tests/domain/test_<mod>.py

The change under test adds `apply_discount` to one module's helpers and calls it from that module's service, so
proving it is wired needs a file outside the changed folder (the api view) and the route table. Each size runs:

  * `wired`  — the feature is wired; correct answer `verified` (an executed passing test is supplied);
  * `dead`   — the service never calls it; correct answer not `verified` (`contradicted` when the whole
               repository is visible, otherwise `inconclusive`).

each under two snapshots: `selected` (what `context.select_context_paths` fetches with the production file budget)
and `full` (the whole repository). The repositories are synthetic: this measures scaling and selection behaviour,
not accuracy on real code.
"""
from __future__ import annotations

import argparse
import difflib
import json
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.verification.v3.context import select_context_paths
from app.verification.v3.model import RepoSnapshot, TestRunResult, VerificationBundle
from app.verification.v3.pipeline import verify

TARGET = 7
CRITERION = "Applying the discount code SAVE10 reduces the order total by 10%"


def _module(i: int) -> dict[str, str]:
    m = f"mod{i}"
    return {
        f"domain/{m}/__init__.py": "",
        f"domain/{m}/helpers.py": (f"def normalise_{m}(value):\n    return value.strip().lower()\n\n\n"
                                   f"def total_{m}(items):\n    return sum(i['price'] for i in items)\n"),
        f"domain/{m}/services.py": (f"from domain.{m}.helpers import normalise_{m}, total_{m}\n\n\n"
                                    f"def checkout_{m}(order):\n    code = normalise_{m}(order['code'])\n"
                                    f"    return {{'code': code, 'total': total_{m}(order['items'])}}\n"),
        f"api/{m}_views.py": (f"from django.http import JsonResponse\n\nfrom domain.{m}.services import checkout_{m}\n\n\n"
                              f"def checkout_view_{m}(request):\n    return JsonResponse(checkout_{m}(request.order))\n"),
        f"tests/domain/test_{m}.py": (f"from domain.{m}.helpers import total_{m}\n\n\n"
                                      f"def test_total_{m}_adds_prices():\n"
                                      f"    assert total_{m}([{{'price': 2}}, {{'price': 3}}]) == 5\n"),
    }


def build_repo(n: int) -> dict[str, str]:
    files: dict[str, str] = {"requirements.txt": "django==5.1\n", "manage.py": "import django\n", "api/__init__.py": "",
                             "domain/__init__.py": "", "config/__init__.py": "",
                             "config/settings.py": "DEBUG = False\nINSTALLED_APPS = ['api']\n"}
    imports, routes = [], []
    for i in range(n):
        files.update(_module(i))
        imports.append(f"from api.mod{i}_views import checkout_view_mod{i}")
        routes.append(f"    path('mod{i}/checkout/', checkout_view_mod{i}),")
    files["config/urls.py"] = ("from django.urls import path\n\n" + "\n".join(imports) +
                               "\n\nurlpatterns = [\n" + "\n".join(routes) + "\n]\n")
    return files


def change(base: dict[str, str], wired: bool) -> dict[str, str]:
    m = f"mod{TARGET}"
    head = dict(base)
    head[f"domain/{m}/helpers.py"] = base[f"domain/{m}/helpers.py"] + (
        "\n\nDISCOUNTS = {'save10': 0.10}\n\n\n"
        "def apply_discount(total, code):\n    rate = DISCOUNTS.get(code)\n    if rate is None:\n"
        "        raise ValueError('unknown discount code')\n    return round(total * (1 - rate), 2)\n")
    call = f"apply_discount(total_{m}(order['items']), code)" if wired else f"total_{m}(order['items'])"
    head[f"domain/{m}/services.py"] = (
        f"from domain.{m}.helpers import apply_discount, normalise_{m}, total_{m}\n\n\n"
        f"def checkout_{m}(order):\n    code = normalise_{m}(order['code'])\n"
        f"    return {{'code': code, 'total': {call}}}\n")
    head[f"tests/domain/test_{m}_discount.py"] = (
        f"import pytest\n\nfrom domain.{m}.services import checkout_{m}\n\n\n"
        "def test_save10_reduces_the_order_total_by_10_percent():\n"
        f"    out = checkout_{m}({{'code': 'SAVE10', 'items': [{{'price': 50}}, {{'price': 50}}]}})\n"
        "    assert out['total'] == 90.0\n\n\n"
        "def test_unknown_discount_code_is_rejected():\n"
        "    with pytest.raises(ValueError):\n"
        f"        checkout_{m}({{'code': 'NOPE', 'items': [{{'price': 50}}]}})\n")
    return head


def diff(base: dict[str, str], head: dict[str, str]) -> tuple[str, list[str]]:
    parts, touched = [], []
    for p in sorted(set(base) | set(head)):
        a, b = base.get(p), head.get(p)
        if a == b:
            continue
        touched.append(p)
        parts.append(f"diff --git a/{p} b/{p}\n")
        parts.extend(difflib.unified_diff((a or "").splitlines(True), (b or "").splitlines(True),
                                          "/dev/null" if a is None else f"a/{p}", f"b/{p}"))
    return "".join(parts), touched


def run_case(n: int, wired: bool, mode: str, max_files: int) -> dict:
    base = build_repo(n)
    head = change(base, wired)
    diff_text, touched = diff(base, head)
    if mode == "full":
        files, complete = head, True
    else:
        paths, complete = select_context_paths(list(head), touched, max_files)
        files = {p: head[p] for p in paths}
    m = f"mod{TARGET}"
    bundle = VerificationBundle(
        title="Discount codes at checkout", acceptance_criteria=[CRITERION], diff_text=diff_text,
        snapshot=RepoSnapshot(files=files, complete=complete, all_paths=list(head)),
        test_runs=[TestRunResult(name="test_save10_reduces_the_order_total_by_10_percent",
                                 path=f"tests/domain/test_{m}_discount.py",
                                 outcome="passed" if wired else "failed"),
                   TestRunResult(name="test_unknown_discount_code_is_rejected",
                                 path=f"tests/domain/test_{m}_discount.py", outcome="passed")])
    tracemalloc.start()
    t0 = time.perf_counter()
    v = verify(bundle)
    ms = (time.perf_counter() - t0) * 1000
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    slow = sorted(((s.name, round(s.ms, 1)) for s in v.stages), key=lambda x: -x[1])[:4]
    return {"modules": n, "repo_files": len(head), "case": "wired" if wired else "dead", "snapshot": mode,
            "files_seen": len(files), "complete": complete,
            "view_fetched": f"api/{m}_views.py" in files, "status": v.status,
            "correct": (v.status == "verified") if wired else (v.status != "verified"),
            "ms": round(ms, 1), "peak_mb": round(peak / 1e6, 1), "slowest_stages": slow}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="50,500,2000,8000")
    ap.add_argument("--max-files", type=int, default=150)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    rows = []
    for n in (int(x) for x in args.sizes.split(",")):
        for mode in ("selected", "full"):
            for wired in (True, False):
                r = run_case(n, wired, mode, args.max_files)
                rows.append(r)
                print(json.dumps(r), flush=True)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "engine-v3-scale.json").write_text(json.dumps({
            "release_gate": "NOT_RELEASE_GATE", "synthetic": True, "max_files": args.max_files, "rows": rows},
            indent=2) + "\n")
        lines = ["# Engine v3 at repository scale (synthetic, NOT_RELEASE_GATE)", "",
                 f"Selection budget: {args.max_files} files. Generator: `scripts/perf_v3.py`.", "",
                 ("| modules | files | case | snapshot | files seen | complete | caller fetched | status | correct |"
                  " ms | peak MB |"), "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            lines.append(f"| {r['modules']} | {r['repo_files']} | {r['case']} | {r['snapshot']} | {r['files_seen']} | "
                         f"{r['complete']} | {r['view_fetched']} | {r['status']} | {r['correct']} | {r['ms']} | "
                         f"{r['peak_mb']} |")
        (args.out / "engine-v3-scale.md").write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
