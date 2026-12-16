# Exploratory Hybrid Engine v2 (`--ai-judge`) Benchmark — AI_DRAFT_ONLY / NOT_RELEASE_GATE

- **Date:** 2026-12-16
- **Engine:** `app.verification.pipeline.verify_v2` (`ENGINE_VERSION = 2.0.0-alpha.1`, `use_ai_judge = True`, live Anthropic `claude-opus-5`)
- **Command:** `cd apps/api && unset ANTHROPIC_BASE_URL && python scripts/benchmark_v2.py --mode exploratory --ai-judge --workers 6 --out ../../docs/transformation/benchmark`
- **Raw artifact:** `docs/transformation/benchmark/exploratory-v2-hybrid-ai-draft.json`
- **Label source:** `apps/api/evals/independent/ai_drafts/benchmark_handoff/VeriSprint_reviewer_a_AI_draft.csv` (**AI-assisted draft only — NOT independent human ground truth**). Official `evals/independent/labels/` remains untouched (0/100 human-labelled). Design key was NOT read.

## Progression: v1 Baseline vs v2 Deterministic vs v2 Hybrid (`claude-opus-5`)

| Metric | v1 Baseline (All 100) | v2 Deterministic (All 100) | v2 Hybrid (All 100) | v2 Hybrid Tuning (67) | v2 Hybrid Held-out (33, unseen) |
|---|---:|---:|---:|---:|---:|
| Overall agreement | 34.0% | 74.0% | 73.0% (CI 63.6–80.7%) | 68.7% (46/67) | **81.8%** (27/33, CI 65.6–91.4%) |
| False approvals (all non-verified) | 35 / 88 | 5 / 88 | **0 / 88** (CI 0–4.2%) | **0 / 58** | **0 / 30** (CI 0–11.4%) |
| Critical false approvals | 21 / 62 | 3 / 62 | **0 / 62** (CI 0–5.8%) | **0 / 32** | **0 / 30** (CI 0–11.4%) |
| False rejections | 4 / 12 | 5 / 12 | **12 / 12** (0 predicted `verified`) | 9 / 9 | 3 / 3 |
| Verified P / R / F1 | 18.6% / 66.7% / 29.1% | 58.3% / 58.3% / 58.3% | n/a / 0% / 0% | n/a / 0% / 0% | n/a / 0% / 0% |
| Partial P / R / F1 | 40% / 50% / 44% | 65.8% / 69.4% / 67.6% | **69.2% / 75.0% / 72.0%** | 65.4% / 68.0% / 66.7% | **76.9% / 90.9% / 83.3%** |
| Contradicted P / R / F1 | 100% / 6.3% / 11.8% | 85.7% / 93.8% / 89.6% | **85.7% / 93.8% / 89.6%** | 78.3% / 90.0% / 83.7% | **100% / 100% / 100%** (12/12) |
| Inconclusive P / R / F1 | 20.0% / 12.5% / 15.4% | 60.0% / 37.5% / 46.2% | 43.8% / **87.5%** / 58.3% | 36.4% / 80.0% / 50.0% | 60.0% / **100%** / 75.0% |
| Unverifiable P / R / F1 | n/a / 0% / 0% | 100% / 71.4% / 83.3% | **100% / 71.4% / 83.3%** | 100% / 100% / 100% | 100% / 33.3% / 50.0% |
| Citation validity / entailment | 100% / n/a | 100% / 74.1% | **100% (324/324) / 74.1%** | — | — |
| Latency per case (p50 / p95 / max) | 0.045 / 0.079 / 0.085 ms | 0.382 / 0.763 / 0.910 ms | **10,360 / 18,373 / 21,306 ms** | — | — |
| Live AI cost (100 cases) | \$0.00 | \$0.00 | **\$1.2277** (\$0.0123/case; 96,841 in / 62,480 out tokens) | — | — |
| Run errors | 0 | 0 | **0** | 0 | 0 |

## Key Architectural Finding (Why False Rejections = 12/12)

1. **Zero false approvals (`0/88`, `0/30` critical held-out):** Adding `claude-opus-5` eliminated every remaining false approval from the deterministic pass and boosted held-out overall agreement to **81.8%** (`27/33`), with **100% contradicted F1** (`12/12`) and **100% inconclusive recall** (`3/3`).
2. **Over-abstention on synthetic 3-line snippets (`0` predicted `verified`, `12/12` false rejections):** Because the AI judge system prompt strictly forbids assuming a function is wired/reachable unless shown in the diff, `claude-opus-5` downgraded all 12 synthetic "verified" cases to `partial` (`10`) or `inconclusive` (`2`) — noting that the 3-line pseudocode excerpts lack caller/route wiring and real executable tests.
3. **Implication:** This confirms why a **fresh, repository-separated, real-code blind holdout** (with real multi-file context including routes/callers and tests) is essential before calibrating the AI judge's reachability strictness or enabling enforced checks.

## Release Gate Decision: **NOT MET / NOT READY**

- Labels are AI-assisted drafts (`NOT_RELEASE_GATE`), not independent two-reviewer human ground truth.
- `verified` precision is undefined (`0` predicted `verified`; gate requires >= 90% with meaningful recall).
- Zero observed critical false approvals (`0/30`, Wilson 95% CI `0%–11.4%`) does not prove zero risk.
- GitHub verification checks remain **advisory** and `VERIFICATION_ENGINE_VERSION` remains `v1` by default until independent human-labelled blind holdout gates pass.
