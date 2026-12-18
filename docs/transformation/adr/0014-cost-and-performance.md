# ADR-0014: Verification cost and performance

- **Status:** Accepted (advisory engine; no enforcement change)
- **Date:** 2026-12-18
- **Related:** ADR-0008 (engine v3), ADR-0011 (stored verdicts), ADR-0013 (verdict contract)

The detailed wording of Phase 9 was not available, only its title, "cost and performance". It was read as: measure where
a verification run spends time and money, remove waste without changing any verdict, and make sure AI spend is priced,
capped and recorded.

## What was wrong

1. **The stored evidence could depend on the process.** The engine walked Python sets in places where the first match
   wins. Set order changes with the process hash seed, so two workers could cite a different line, symbol or path for the
   same input. Statuses did not differ in the cases measured. Repeats inside one process cannot show this.
2. **Every requirement re-analysed the same change.** Ten requirements on a large commit took 58 s; nearly all of it was
   the same parsing, reachability and test reading, ten times.
3. **Reachability searched every test file once per changed symbol**, about 60% of one verification.
4. **AI spend did not count.** The AI cost was inside the verdict, but the audit run recorded 0 tokens and only compute, so
   the monthly cap never saw it. Agent and PR checks recorded none at all.
5. **The per-verification AI budget could be overshot** by one call, and criteria skipped for budget were not disclosed.
6. **Wrong prices and lost charges.** The v2 judge priced every model at $3/$15 per million tokens. A call that was billed
   but cut off, declined or malformed was recorded as free.
7. **v2 blocked the server** while it downloaded diffs and waited for the model; the static audit did the same for its
   downloads. Stored diffs were downloaded again for every requirement.
8. AI calls outside verification (commit analysis, confidence, drift, chat, reports) were recorded nowhere.

## Decisions

- **Sets are walked in sorted order** wherever order can reach the output. A test runs four processes with different hash
  seeds and requires identical verdicts; it was confirmed to fail without the fix.
- **`AnalysisSession` (v3/session.py): one change analysed once per run.** It belongs to one run, matches on the exact diff,
  snapshot and claims, never keeps an analysis with a failed stage, and is bypassed by fault injection. Reused stages
  are marked `reused` with 0 ms in the stored verdict. There is no cross-run or cross-workspace analysis cache.
- **Test references use a word lookup** that gives the same answer as the regular expression it replaces.
- **One price table (`app/llm_usage.py`)**, by the model that answered. An unknown model is charged at the highest known rate.
- **An AI call starts only if its worst case fits** both the per-verification budget and what the workspace has left this
  month. Skipped criteria are counted and listed as a limitation. Skipping AI can never approve anything by itself:
  deterministic rules decide, and in v3 AI can only withhold.
- **AI answers are reused for byte-identical questions**: same repository and installation, model, prompt, schema, criterion
  and code. In memory, per process, at most 1,024 answers. The verdict shows how many were reused.
- **All engines run in a worker thread**, and a run downloads each stored diff once.
- **Other AI calls** are written as `llm_calls`, `llm_input_tokens`, `llm_output_tokens` and `llm_cost_usd` metrics. They are not
  attributed to a workspace, because several jobs share a process and a wrong attribution would be worse than none.
- V1 and V2 verdict rules, prompts and limits are untouched; only V2's cost figure changed.

## Measurements

One project run of 10 requirements, engine v3, AI off, cold cache, on real commits of this repository
(`benchmark/cost-performance-phase9.json`, `scripts/bench_project_run.py`):

| Change | Before | After |
|---|---|---|
| API, 890 KB diff | 57.7–58.8 s | 4.3–4.5 s |
| API, 24 KB diff | 13.8–14.4 s | 2.1–2.2 s |
| Web, 15 KB diff | 4.6–4.8 s | 1.1–1.2 s |

Each further requirement costs 0.01–0.05 s instead of 0.4–5.7 s. The 30 verdicts are identical to those before sharing.
The session held 36 MB for the largest change. Measured on a laptop, not on production hardware, and without the GitHub
download of the repository.

AI cost is an estimate, since no paid call was made: a criterion's prompt is about 21,000 characters, so one call costs at
most about $0.12 on `claude-opus-5-5`. With the default $0.25 budget, two to a handful of criteria per requirement get an
AI reading.

## Limits

- The month's budget is read when a run starts. Dashboard and push runs hold a lock; agent checks and MCP claims do not,
  so concurrent ones can together exceed the remainder, each by at most its own per-verification budget per claim.
- The SDK may retry a timed-out call; if the provider bills the abandoned attempt, it is not seen here.
- The AI answer cache is lost on restart and not shared between workers.
- Commit analysis, the largest AI use outside verification, is now measured but still not capped in dollars (only by the
  backfill commit and trial repository limits).
- The first requirement of a run still takes 2–4 s of CPU on a large change, and the GitHub download comes on top.

## Rollback

Revert this change set. There is no migration. Verdicts stored with the new `reused`, `cached` and `skipped_budget` fields
stay valid: the seal covers whatever was stored. To switch off only the sharing, stop passing `session` in
`engine_select.py`.
