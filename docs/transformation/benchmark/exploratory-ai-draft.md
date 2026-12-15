# Exploratory engine benchmark — AI_DRAFT_ONLY / NOT_RELEASE_GATE

Date 2026-12-15 · base commit a8da16e + uncommitted changes · `python scripts/exploratory_benchmark.py --out docs/transformation/benchmark`
Raw output: `exploratory-ai-draft.json`.

**Not human ground truth.** Labels are `evals/independent/ai_drafts/benchmark_handoff/VeriSprint_reviewer_a_AI_draft.csv`, written by an AI. They are not copied into `labels/`, the design key was not read, and no second reviewer exists. Official status: `python scripts/independent_eval.py status` → 0/100 labelled.

Engine: `app.assurance.verify_requirement_against_evidence`, the function the API calls (`routers/assurance.py:902`). Rule-based, no model calls, no mock. The engine is given requirement, commits, derived evidence, tickets and findings; not the diff.

| | all (100) | tuning (67) | held-out (33) |
|---|---|---|---|
| Agreement with draft | 34% (CI 25–44%) | 40% | 21% |
| False approvals (any) | 35/88 | 22/58 | 13/30 |
| False approvals, critical | 21/62 | 8/32 | 13/30 |
| False rejections | 4/12 | 3/9 | 1/3 |
| Abstentions (inconclusive/unverifiable) | 5 | 3 | 2 |

Verified: precision 18.6% (8/43), recall 67% (8/12). Citation validity 143/143. Latency p50 0.045 ms, p95 0.079 ms per case. Model cost $0 (the verdict step makes no model calls; evidence derivation, which does use a model, is outside this benchmark).

Main failure: of 32 draft-`contradicted` cases the engine says verified in 12 and partial in 17, and it never answers `unverifiable` where the draft does (3→inconclusive, 4→partial). Stubs, unwired code and default-off flags show only in the diff, which the engine does not see.

Release gate (proposed, `03_QA_SECURITY_ACCEPTANCE.md`): NOT MET on any reading of these numbers. Zero critical held-out false approvals is required; the draft implies 13/30. Final verdict waits for human labels. The draft is stricter than the case author may have intended, so numbers could move, but not likely enough to pass.

Caveats: cases were drafted by AI in the same repo as the engine (12-11) and the engine was edited afterwards (12-12), so the held-out split is not demonstrably unseen; a fresh blind holdout is needed before any release claim. Nothing was tuned in this pass.
