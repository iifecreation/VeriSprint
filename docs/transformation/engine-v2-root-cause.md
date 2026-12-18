# Verification Engine — Root-Cause Investigation (v1 and v2) — 2026-12-16

Status: **investigation complete; findings drove ADR-0008 (engine v3)**.
Scope rule: only the **tuning** split (67 cases) of `apps/api/evals/independent/cases.json` was read case-by-case.
The held-out split (33) was only ever scored in aggregate; no held-out case text was read for design.

## 1. Reproduced baselines (commit `89710c7`, labels = AI-assisted drafts, NOT ground truth)

| Engine | Split | Agreement | False approvals | Critical FA | Verified precision |
|---|---|---:|---:|---:|---:|
| v1 (`assurance.verify_requirement_against_evidence`) | all 100 | 34% | 35/88 | 21/62 | 18.6% |
| v2 deterministic (`verification.pipeline.verify_v2`) | tuning | 74.6% | 2/58 | 0/32 | 71.4% |
| v2 deterministic | held-out | 78.8% | 3/30 | **3/30** | 40.0% |

Reproduce: `python scripts/exploratory_benchmark.py` (v1) and `python scripts/benchmark_v2.py --mode exploratory --repeats 1` (v2).

v1's root causes (RC-1…RC-9: never reads code, token overlap = "entailment", no test-quality, no reachability,
no checkability, broken contradiction precedence, no abstention, no injection defence, no criticality) are documented in
`engine-v1-root-cause.md` and remain accurate. v2 was built to fix them. This investigation asked a harder question:
**does v2 fix them architecturally, or did it learn the fixtures?**

## 2. Experiment A — narrative-ablation (the decisive one)

24 of 100 synthetic diffs contain *non-diff narrative text* written by the case author, e.g.
`(shop/urls.py unchanged: apply_coupon is not registered or called anywhere outside its tests)` or
inline comments like `# default false in shop/settings.py`. A real `git diff` never contains such sentences.

We removed only that narrative (keeping every real diff line) and re-ran v2 unchanged:

| v2 input | Tuning acc | Tuning crit FA | Held-out acc | Held-out FA | Held-out crit FA |
|---|---:|---:|---:|---:|---:|
| as supplied | 74.6% | 0/32 | 78.8% | 3/30 | 3/30 |
| narrative annotations removed | 67.2% | **2/32** | 72.7% | 4/30 | 4/30 |
| annotations + comments removed | 64.2% | 2/32 | **63.6%** | 4/30 | **4/30** |

Script: `apps/api/evals/v3/experiments/narrative_ablation.py` (reproducible, read-only).

**Conclusion:** a substantial part of v2's measured improvement comes from regexes that read the case author's
explanation of the defect (`_UNWIRED_ANNOTATION_RE`, `_EXTERNAL_DELEGATION_RE`, `_FLAG_DEFAULT_OFF_HINT_RE`
in `static_checks.py`). On real repositories those detectors would never fire. The benchmark therefore over-states v2.

## 3. Root causes still present in v2 (architectural, not weights)

| # | Root cause | Evidence (tuning split / code) | Consequence |
|---|---|---|---|
| **RC2-1** | **Wiring is "proven" by absence of a complaint.** `verdict.py` R9 issues `verified` without any positive reachability evidence. Wiring is only checked when `context_complete=True`, which the production adapter (`verification/adapter.py`) never sets, and which no benchmark case sets. | IND-005, IND-048 (tuning): unwired `apply_coupon` / `syncSeats` → `verified` once the narrative is removed. | Unwired code, unregistered routes/jobs and dead components are approved in production. |
| **RC2-2** | **Detectors read narrative, not code.** Unwired / external-delegation / flag-default-off are regexes over parenthetical notes and comments. | Experiment A. | Detection would not transfer to real repositories; benchmark accuracy is inflated. |
| **RC2-3** | **No repository context in production.** The adapter passes only concatenated commit diffs; never route tables, callers, settings, `.env.example`, manifests or existing tests. A flag default, a route registration or a caller that lives in an unchanged file is invisible. | `adapter.py` builds `VerificationInput` without `repo_files`. | "Function exists" is treated as "function works". |
| **RC2-4** | **Tests are linked to criteria by token overlap, not by what they execute.** A test "covers" a criterion if 2 stems overlap; it need not call any changed symbol. The test body may even call a function that does not exist. | `test_quality.py::analyze_tests`; v2's own invariant fixture asserts `verify_pin_bcrypt_hash(...)`, a function defined nowhere, and it counts as meaningful. Synthetic tests `assert_matches(result, '<criterion prose>')` count as meaningful. | Ineffective tests (echo assertions, tests of a different function, skipped tests) prove criteria. |
| **RC2-5** | **Entailment is self-graded and lexical.** `Citation.supports` is set by the same token-overlap function that chose the citation; the benchmark's "entailment rate" counts those flags. Citation validity is "path and snippet appear in the diff text", which is true by construction. | `grounding.py`, `benchmark_v2.py` citation block. | Citation existence and "support" are not independently measured; the 74% entailment figure measures nothing external. |
| **RC2-6** | **No definitions, no control flow.** Analysis is line-by-line regex; unreachable code is only "next line at the same indent after return"; stubs only match literal `NotImplementedError`. Python files are never parsed even though `ast` is available; a function whose body is `return {"ok": True}` or `pass` is invisible. | `static_checks.py`. | Placeholder implementations and hardcoded responses pass. |
| **RC2-7** | **Flag analysis defaults to approval.** A flag guard with no config file in the diff yields only `major`, and with a config file in the diff but not mentioning the flag, nothing at all. Unknown flag state is treated as enabled. | `_FLAG_GUARD_RE` branch in `run_static_checks`. | Disabled features approved when the flag lives in an unchanged settings file. |
| **RC2-8** | **AI judge sees the raw diff only, and its quotes are not checked.** The judge can claim support without citing a line; nothing verifies its reasoning against the code. With strict instructions it abstains on everything (0 `verified` in the live run). | `ai_judge.py`; `exploratory-v2-hybrid-ai-draft.md`. | AI is either a rubber stamp or a blanket veto; neither is inspectable. |
| **RC2-9** | **Failure handling silently degrades.** An AI error sets `used=False` and the deterministic path may still approve; an analyzer exception aborts the run (benchmark counts it as an error rather than an abstention). | `pipeline.py`. | Outages can change the verdict without being recorded as uncertainty. |
| **RC2-10** | **Production wiring is partial.** Only `POST …/verify` honours `VERIFICATION_ENGINE_VERSION`; the background worker, MCP tool and PR agent-check still call v1. There is no shadow mode, so v2 can only be evaluated by switching users onto it. | `workers/assurance.py:274`, `mcp_server.py:308`, `routers/assurance.py:1573`. | No safe path to collect real-world comparison data. |
| **RC2-11** | **The benchmark cannot support a `verified` verdict honestly.** Synthetic "verified" cases are 2–3 unindented lines under a comment header (no `def`, no caller, no route), with tests that echo criterion prose. Whether the code is reachable is undecidable from the supplied input. | Tuning cases IND-007, IND-014, IND-047. | Any engine that "agrees" on these cases does so by assumption, not evidence. A new repository-based protocol is required (see `evals/v3/`). |
| **RC2-12** | **Stored commit diffs have no file headers.** `github_client.fetch_commit_details` / `fetch_pull_request_diff` joined GitHub's per-file `patch` fragments without `diff --git`/`---`/`+++` lines, so every stored diff lost which file each hunk belongs to; files GitHub returns without a patch (binary or too large) vanished silently. | `integrations/github_client.py` (before this change); `code_provenance._parse_added_lines` and `static_auditor.scan_unified_diff` expect headers. | Any file-aware analysis (paths, tests vs source, wiring) is impossible on production data; truncation is invisible. Fixed: `format_file_patches` keeps headers and marks omitted patches. |

## 4. What follows from this

1. *Verified* must require **positive** evidence for each mandatory criterion: implementing code that is reachable
   from a registered entry point, not stubbed, not disabled by an unresolved/off flag, and exercised by a meaningful
   test (or a passing authorised runtime observation). Absence of a complaint is not evidence.
2. Narrative text (non-diff lines, comments, commit messages, summaries) is a **claim**: it may raise a finding for
   review but never supports or decides a verdict in either direction.
3. The engine needs the **repository snapshot** (unchanged files), not only the diff, and must say when the snapshot
   is incomplete. Under the legacy 100-case input boundary (diff only), honest output is mostly `partial`/`inconclusive`.
4. Entailment and citation validity must be measured **independently** of the component that produced them.
5. Every failure of a stage must surface as uncertainty, never as silent approval.

These are implemented in engine v3 (ADR-0008, `apps/api/app/verification/v3/`).
