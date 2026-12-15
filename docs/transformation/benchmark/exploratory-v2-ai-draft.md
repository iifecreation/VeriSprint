# Exploratory Engine v2 Benchmark — AI_DRAFT_ONLY / NOT_RELEASE_GATE

- **Date:** 2026-12-15
- **Engine:** `app.verification.pipeline.verify_v2` (`ENGINE_VERSION = 2.0.0-alpha.1`, deterministic mode: `ai_judge_enabled = false`)
- **Protocol:** `v2-e2e-diff` (`python apps/api/scripts/benchmark_v2.py --mode exploratory --out docs/transformation/benchmark`)
- **Raw artifact:** `docs/transformation/benchmark/exploratory-v2-ai-draft.json`
- **Label source:** `apps/api/evals/independent/ai_drafts/benchmark_handoff/VeriSprint_reviewer_a_AI_draft.csv` (**AI-assisted draft only — NOT independent human ground truth**). Official `evals/independent/labels/` remains untouched (0/100 human-labelled). Design key was NOT read. Held-out split (`n = 33`) was NOT inspected during design.

## v1 (frozen baseline) vs v2 (deterministic) — Exploratory comparison

> **Important:** v1 and v2 operate under different input protocols. v1 (`4e710c0`) receives only derived `EvidenceItem` summaries and commit metadata (no raw diff). v2 (`v2-e2e-diff`) receives authorized raw `diff_text` alongside requirement and claims. Both are scored here against the same AI-draft labels for exploratory comparison only (`NOT_RELEASE_GATE`).

| Metric | v1 Baseline (All 100) | v2 Deterministic (All 100) | v2 Tuning (67) | v2 Held-out (33) |
|---|---:|---:|---:|---:|
| Overall agreement | 34.0% | **74.0%** (CI 64.6–81.6%) | 74.6% (50/67) | **72.7%** (24/33) |
| False approvals (all non-verified) | 35 / 88 | **5 / 88** | 2 / 58 | 3 / 30 |
| Critical false approvals | 21 / 62 | **3 / 62** | **0 / 32** | **3 / 30** |
| False rejections | 4 / 12 | 5 / 12 | 4 / 9 | 1 / 3 |
| Abstentions (`inconclusive` + `unverifiable`) | 5 | 10 | 7 | 3 |
| Verified precision / recall / F1 | 18.6% / 66.7% / 29.1% | 58.3% / 58.3% / 58.3% | 71.4% / 55.6% / 62.5% | 40.0% / 66.7% / 50.0% |
| Contradicted precision / recall / F1 | 100% / 6.3% / 11.8% | **85.7% / 93.8% / 89.6%** | 78.3% / 90.0% / 83.7% | **100% / 100% / 100%** |
| Unverifiable precision / recall / F1 | n/a / 0% / 0% | **100% / 71.4% / 83.3%** | 100% / 100% / 100% | 100% / 33.3% / 50.0% |
| Citation validity (`path` + snippet in diff) | 143 / 143 (100%) | **324 / 324 (100%)** | — | — |
| Citation entailment (`supports=True`) | not measured | **240 / 324 (74.1%)** | — | — |
| Latency per case (p50 / p95 / max) | 0.045 / 0.079 / 0.085 ms | 0.382 / 0.763 / 0.910 ms | — | — |
| AI processing cost (USD) | \$0.00 | \$0.00 (deterministic mode) | — | — |
| Run errors | 0 | 0 | 0 | 0 |

## Release Gate Decision: **NOT MET / NOT READY**

1. Labels are AI-assisted drafts (`NOT_RELEASE_GATE`), not independent two-reviewer human ground truth.
2. Critical held-out false approvals are **3 / 30** (gate requires **0**).
3. Held-out verified precision is **40.0%** (gate requires **>= 90%**).
4. Full pipeline with `--ai-judge` enabled (live LLM semantic reasoning + cost/latency benchmark) has not yet been run on a human-labelled blind holdout.
5. A fresh, repository-separated, human-reviewed blind holdout is required before any production release claim.
6. GitHub verification checks remain **advisory** until all gates pass.
