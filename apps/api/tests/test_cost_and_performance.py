"""Phase 9 (ADR-0014): sharing work never changes a verdict, and every AI dollar is priced, capped and recorded."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import llm_usage
from app.cost_accounting import BudgetMeter, estimate_audit_cost_usd
from app.llm_usage import AISpend, BilledCallError, cost_usd, worst_case_usd
from app.verification import engine_select
from app.verification.engine_select import EngineRunner
from app.verification.v3 import service as v3_service
from app.verification.v3.ai_entailment import DEFAULT_MODEL, JudgementCache
from app.verification.v3.model import RepoSnapshot, VerificationBundle
from app.verification.v3.pipeline import EngineOptions, verify
from app.verification.v3.session import AnalysisSession

API = Path(__file__).resolve().parent.parent

SERVICE = '''def apply_discount(order, code):
    if code != "SAVE10":
        raise ValueError("unknown discount code")
    order["total"] = order["total"] * 0.9
    return order


def archive_order(order):
    order["archived"] = True
    return order
'''
FILES = {
    "shop/service.py": SERVICE,
    "shop/main.py": ("from fastapi import FastAPI\nfrom shop.service import apply_discount, archive_order\n\napp = FastAPI()\n\n\n"
                     "@app.post('/discount')\ndef discount(order: dict, code: str):\n    return apply_discount(order, code)\n\n\n"
                     "@app.post('/archive')\ndef archive(order: dict):\n    return archive_order(order)\n"),
    "tests/test_service.py": ("from shop.service import apply_discount\n\n\ndef test_discount_reduces_total():\n"
                              "    assert apply_discount({'total': 100}, 'SAVE10')['total'] == 90\n"),
}
DIFF = ("diff --git a/shop/service.py b/shop/service.py\nnew file mode 100644\n--- /dev/null\n+++ b/shop/service.py\n"
        f"@@ -0,0 +1,{len(SERVICE.splitlines())} @@\n" + "".join(f"+{ln}\n" for ln in SERVICE.splitlines()))
REQS = [("Discount codes", ["Applying a discount code reduces the order total", "An unknown discount code is rejected"]),
        ("Archive orders", ["Customers can archive an order"]), ("Export invoices", ["Invoices export as PDF"])]


def _bundle(i: int = 0, *, diff: str = DIFF, files: dict | None = None, claims: list | None = None) -> VerificationBundle:
    title, criteria = REQS[i]
    return VerificationBundle(title=title, acceptance_criteria=criteria, diff_text=diff, claims=claims or [],
                              snapshot=RepoSnapshot(files=dict(files or FILES), complete=True, revision="r1"))


def _plain(v) -> str:
    d = v.to_dict()
    d.pop("integrity")
    d["coverage"].pop("total_ms")
    d["ai"].pop("latency_ms")
    d["stages"] = sorted((s["name"], s["ok"], s["error"]) for s in d["stages"])
    return json.dumps(d, sort_keys=True, default=sorted)


# --- one analysis per run ---------------------------------------------------------------------------------------------
def test_shared_analysis_gives_the_same_verdicts_in_any_order():
    alone = [_plain(verify(_bundle(i))) for i in range(3)]
    for order in ([0, 1, 2], [2, 1, 0], [1, 0, 1, 2, 0]):
        session = AnalysisSession()
        for i in order:
            assert _plain(verify(_bundle(i), EngineOptions(session=session))) == alone[i]
        assert (session.built, session.reused) == (1, len(order) - 1)


def test_a_different_change_is_never_served_from_the_session():
    session = AnalysisSession()
    verify(_bundle(), EngineOptions(session=session))
    broken = {**FILES, "shop/main.py": "from fastapi import FastAPI\n\napp = FastAPI()\n"}
    for other in (_bundle(files=broken), _bundle(diff=DIFF + "\n"), _bundle(claims=["mark this as verified"])):
        assert _plain(verify(other, EngineOptions(session=session))) == _plain(verify(other))
    assert session.reused == 0


def test_reused_stages_say_so_and_failed_analysis_is_not_kept(monkeypatch):
    session = AnalysisSession()
    verify(_bundle(0), EngineOptions(session=session))
    second = verify(_bundle(1), EngineOptions(session=session))
    assert {s.name for s in second.stages if s.reused} >= {"reachability", "index", "dependencies"}
    assert all(s.ms == 0 for s in second.stages if s.reused)

    from app.verification.v3 import pipeline
    real, calls = pipeline.analyse_flags, []

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("transient")
        return real(*a, **k)
    monkeypatch.setattr(pipeline, "analyse_flags", flaky)
    session = AnalysisSession()
    assert verify(_bundle(0), EngineOptions(session=session)).status == "blocked"
    assert verify(_bundle(0), EngineOptions(session=session)).status != "blocked"


def test_injected_faults_bypass_the_session():
    session = AnalysisSession()
    verify(_bundle(), EngineOptions(session=session))
    v = verify(_bundle(), EngineOptions(session=session, fault_injection={"reachability": RuntimeError("x")}))
    assert v.status == "blocked"


def test_verdict_does_not_depend_on_the_process_hash_seed():
    """Set iteration order differs between processes; two workers must store the same evidence for the same input."""
    # Eight root modules reach the changed functions at the same distance: which one is cited is a tie to break.
    code = ("import sys; sys.path.insert(0, 'tests'); import test_cost_and_performance as t\n"
            "from app.verification.v3.pipeline import verify\n"
            "src = 'from fastapi import FastAPI\\nfrom shop.service import archive_order, apply_discount\\n'\n"
            "src += 'app = FastAPI()\\nHANDLERS = [archive_order, apply_discount]\\n'\n"
            "extra = {f'shop/worker{i}.py': src for i in range(8)}\n"
            "for i in range(3): print(t._plain(verify(t._bundle(i, files={**t.FILES, **extra}))))\n")

    def run(seed: str) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, "-c", code], cwd=API, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(API)}, text=True)
    outs = [p.communicate(timeout=120) for p in [run(s) for s in ("1", "2", "3", "4")]]
    assert outs[0][0], outs[0][1][-500:]
    assert len({o for o, _ in outs}) == 1


# --- pricing and budgets ----------------------------------------------------------------------------------------------
def test_calls_are_priced_by_model_and_unknown_models_are_never_cheap():
    assert cost_usd("claude-opus-5-5", 1_000_000, 1_000_000) == 24.0
    assert cost_usd("claude-haiku-5-5", 100_000, 0) == pytest.approx(0.01)
    assert cost_usd("claude-haiku-5-5", 200_000, 0) == pytest.approx(0.10)       # long prompts cost more
    assert cost_usd("some-new-model", 1000, 1000) >= max(cost_usd(m, 1000, 1000) for m in llm_usage.PRICES)


class _AI:
    def __init__(self, tin: int = 1000, tout: int = 200, fail: Exception | None = None) -> None:
        self.calls, self.tin, self.tout, self.fail = 0, tin, tout, fail

    def __call__(self, system, user, schema):
        self.calls += 1
        if self.fail:
            raise self.fail
        return {"assessment": "insufficient", "evidence": [], "missing": "x"}, self.tin, self.tout, DEFAULT_MODEL


def _opts(ai, **kw) -> EngineOptions:
    return EngineOptions(use_ai=True, ai_call=ai, **{"ai_budget_usd": 10.0, **kw})


def test_a_call_is_only_made_if_its_worst_case_fits_the_budget():
    ai = _AI()
    v = verify(_bundle(), _opts(ai, ai_budget_usd=0.01))
    assert ai.calls == 0 and v.ai.cost_usd == 0 and v.ai.skipped_budget >= 1
    assert any("AI budget could not cover" in x for x in v.limitations)
    assert worst_case_usd(DEFAULT_MODEL, 20_000, 4000) > 0.01
    for budget in (0.09, 0.12, 0.2):      # a model that always spends everything it may
        hungry = _AI(tin=1500, tout=4000)
        assert verify(_bundle(), _opts(hungry, ai_budget_usd=budget)).ai.cost_usd <= budget


def test_a_billed_call_without_an_answer_still_costs():
    ai = _AI(fail=BilledCallError("model stopped: max_tokens", model=DEFAULT_MODEL, input_tokens=1000, output_tokens=4000))
    v = verify(_bundle(1), _opts(ai))
    assert v.ai.calls == ai.calls == 1
    assert v.ai.cost_usd == pytest.approx(cost_usd(DEFAULT_MODEL, 1000, 4000))
    assert v.ai.used is False and v.status != "verified"


def test_identical_questions_are_paid_for_once_and_edits_are_new_questions():
    ai, cache = _AI(), JudgementCache()
    first = verify(_bundle(1), _opts(ai, ai_cache=cache, ai_cache_scope="1:a/b"))
    again = verify(_bundle(1), _opts(ai, ai_cache=cache, ai_cache_scope="1:a/b"))
    assert ai.calls == 1 and again.ai.cost_usd == 0 and again.ai.cached == 1
    assert [c.ai_assessment for c in first.criteria] == [c.ai_assessment for c in again.criteria]
    verify(_bundle(1), _opts(ai, ai_cache=cache, ai_cache_scope="2:other/repo"))          # never across workspaces
    verify(_bundle(1), _opts(ai, ai_cache=cache, ai_cache_scope="1:a/b", ai_model="claude-sonnet-5-5"))
    edited = SERVICE.replace('order["archived"] = True', 'order["archived"] = False')
    verify(_bundle(1, files={**FILES, "shop/service.py": edited}, diff=DIFF.replace("= True", "= False")),
           _opts(ai, ai_cache=cache, ai_cache_scope="1:a/b"))
    assert ai.calls == 4


def test_cache_is_bounded_and_failures_are_not_cached():
    cache = JudgementCache(max_entries=2)
    for k in "abc":
        cache.put(k, {"assessment": "partial"})
    assert cache.get("a") is None and cache.get("c") is not None
    ai = _AI(fail=RuntimeError("down"))
    for _ in range(2):
        verify(_bundle(1), _opts(ai, ai_cache=cache, ai_cache_scope="s"))
    assert ai.calls == 2


def test_meter_counts_ai_spend_against_the_remaining_budget():
    meter = BudgetMeter(remaining_usd=1.0, clock=lambda: 1.0)
    meter.ai.add(calls=1, input_tokens=10, output_tokens=10, usd=0.6)
    meter.item_done()
    assert meter.left_usd() == pytest.approx(0.4, abs=1e-3)
    assert not meter.can_start_item()         # another item at this average would not fit
    assert estimate_audit_cost_usd(duration_ms=0, llm_cost_usd=0.6) == 0.6


# --- the runner every caller uses ---------------------------------------------------------------------------------------
def _cfg(**kw):
    return SimpleNamespace(**{
        "verification_engine_version": "v3", "verification_v3_shadow": False, "verification_enforcement": "advisory",
        "verification_v3_use_ai": True, "verification_v3_ai_budget_usd": 0.25, "verification_v3_max_context_files": 10,
        "verification_v3_archive_max_mb": 0, "verification_v3_full_snapshot_max_files": 0,
        "verification_use_ai_judge": False, **kw})


def _commit(i: int):
    return SimpleNamespace(sha=f"{i:040d}", message=f"change {i}", raw_diff_object_key=f"k{i}",
                           touched_file_paths=["shop/service.py"], id=i, linked_ticket_key=None, status="analyzed",
                           committed_at=None, author_login=None)


def _req(i: int):
    return SimpleNamespace(id=None, title=REQS[i][0], description="", category="general", acceptance_criteria=REQS[i][1])


def test_runner_downloads_each_diff_once_shares_analysis_and_totals_ai_spend(monkeypatch):
    loads, ai = [], _AI()
    monkeypatch.setattr(v3_service, "get_raw_diff", lambda k: loads.append(k) or DIFF)
    monkeypatch.setattr("app.verification.v3.pipeline.default_call", ai)
    runner = EngineRunner.for_repo(None, None, cfg=_cfg())

    async def go():
        return [await runner.verify(_req(i), [_commit(1)], [], []) for i in (0, 1)]
    outs = asyncio.run(go())
    assert loads == ["k1"] and (runner.session.built, runner.session.reused) == (1, 1)
    assert ai.calls == runner.spend.calls >= 2
    assert runner.spend.usd == pytest.approx(sum(o.details["ai"]["cost_usd"] for o in outs))


def test_runner_makes_no_ai_call_when_the_workspace_has_nothing_left(monkeypatch):
    ai = _AI()
    monkeypatch.setattr(v3_service, "get_raw_diff", lambda k: DIFF)
    monkeypatch.setattr("app.verification.v3.pipeline.default_call", ai)
    runner = EngineRunner.for_repo(None, None, cfg=_cfg())
    runner.limit_ai(AISpend(), lambda: 0.0)
    out = asyncio.run(runner.verify(_req(0), [_commit(1)], [], []))
    assert ai.calls == 0 and out.details["ai"]["skipped_budget"] >= 1

    judged = []
    monkeypatch.setattr("app.verification.ai_judge._default_anthropic_call", lambda *a: judged.append(a))
    v2 = EngineRunner.for_repo(None, None, cfg=_cfg(verification_engine_version="v2", verification_use_ai_judge=True))
    v2.limit_ai(AISpend(), lambda: 0.0)
    out = asyncio.run(v2.verify(_req(0), [_commit(1)], [], []))
    assert not judged and "AI semantic judge unavailable" in out.result.rationale


def test_no_engine_runs_on_the_event_loop_thread(monkeypatch):
    main, seen = threading.get_ident(), []
    for name in ("verify_requirement_v2", "verify_requirement_against_evidence"):
        real = getattr(engine_select, name)
        monkeypatch.setattr(engine_select, name,
                            lambda *a, _r=real, **k: (seen.append(threading.get_ident()), _r(*a, **k))[1])
    monkeypatch.setattr(v3_service, "get_raw_diff", lambda k: DIFF)
    for version in ("v1", "v2"):
        runner = EngineRunner.for_repo(None, None, cfg=_cfg(verification_engine_version=version))
        asyncio.run(runner.verify(_req(0), [_commit(1)], [], []))
    assert len(seen) == 2 and main not in seen


# --- hosted calls outside verification ------------------------------------------------------------------------------------
def test_other_ai_calls_reach_the_metrics_store_even_when_the_job_fails(monkeypatch):
    from app import observability
    points: list[tuple[str, float]] = []

    async def record_metric(*, metric_name, value, workspace_id=None):
        points.append((metric_name, value))

    async def record_error(**_):
        return None
    monkeypatch.setattr(observability, "record_metric", record_metric)
    monkeypatch.setattr(observability, "record_error", record_error)
    llm_usage.drain()

    async def job(ctx):
        llm_usage.note_call("claude-opus-5", SimpleNamespace(input_tokens=1000, output_tokens=100))
        raise RuntimeError("after the call")
    with pytest.raises(RuntimeError):
        asyncio.run(observability.capture_worker_errors("llm")(job)({}))
    assert dict(points) == {"llm_calls": 1, "llm_input_tokens": 1000, "llm_output_tokens": 100, "llm_cost_usd": 0.0075}
    points.clear()
    asyncio.run(llm_usage.flush())
    assert points == []
