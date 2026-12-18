# ADR-0008: Evidence-first verification engine (v3)

- Status: **Accepted for shadow-mode evaluation. EXPERIMENTAL — not production-ready.**
- Date: 2026-12-16
- Supersedes: nothing. v1 (`app/assurance.py`) and v2 (ADR-0007, `app/verification/`) stay unchanged as
  reproducible baselines (`apps/api/evals/baselines/`, guarded by `tests/test_engine_baselines_frozen.py`).
- Root-cause analysis: [`engine-v1-root-cause.md`](../engine-v1-root-cause.md),
  [`engine-v2-root-cause.md`](../engine-v2-root-cause.md) (RC2-1 … RC2-12).

## Context

The exploratory benchmark showed v1 approving incomplete, unwired, disabled and placeholder work (34% agreement,
19% verified precision, 35 potential false approvals). v2 improved the numbers, but the ablation experiment shows
most of that came from reading *narrative* (comments and notes stating "not wired", "flag off"), not code: with the
narrative removed v2 approves unwired code again. Both engines decide "verified" when nothing complains, rather
than when evidence proves each criterion. The production path also never gave either engine the repository
(only stored diffs, which had lost their file headers — RC2-12).

The fix is architectural, not a matter of weights: **verified must be earned with positive, inspectable evidence
per acceptance criterion**, and every gap in that evidence must surface as partial / inconclusive / blocked.

## Decision

Build engine v3 (`apps/api/app/verification/v3/`, `3.0.0-alpha.1`) as a deterministic, evidence-first pipeline
with AI in a strictly subordinate role, run it in **shadow mode** beside the configured engine, and keep every
engine **advisory** until a fresh, independent, human-labelled blind holdout passes the release gates below.

### Inputs (the only things the engine may read)

`VerificationBundle`: requirement (title, description, category, acceptance criteria), unified diff, repository
snapshot at the head commit (with an explicit `complete` flag), claims (commit messages, ticket titles — never
evidence), executed test results, authorised runtime observations. Never labels, design keys, reviewer notes,
previous verdicts or human reviews (enforced by `test_engine_never_reads_labels_or_review_data`).

### Pipeline (each stage isolated; any exception ⇒ `blocked`)

| stage | module | capability (from the brief) |
|---|---|---|
| parse diff, separate narrative | `changes.py` | source/diff analysis; narrative becomes claims only |
| materialise post-change files, cross-check diff vs snapshot | `changes.py` | evidence provenance |
| untrusted-input quarantine | `untrusted.py` | prompt-injection defence (normalise, detect, strip, nonce-wrap) |
| requirement decomposition, checkability, criticality | `requirements.py` | AC decomposition; security-critical classification; vague ⇒ unverifiable |
| symbol index (Python `ast`; brace/indent scanner for JS/TS/PHP/Go/Java/Kotlin/C#/Ruby) | `symbols.py` | static analysis |
| entry points and reachability graph | `reachability.py` | reachability; route/component/job wiring; string-keyed dispatch (gates, events) |
| feature-flag resolution against production config | `flags.py` | flag / environment configuration |
| stubs, hardcoded returns, fake data, TODO, disabled/unreachable code, secrets, SQLi, dead UI | `placeholders.py` | mock / stub / placeholder detection |
| dependency and integration checks | `deps.py` | missing modules, undeclared deps, undefined calls, external delegation |
| test extraction and quality, linked by execution (calls, HTTP routes with verb matching) | `tests_analysis.py` | test quality / meaningful assertions |
| criterion → code linking with construct checks (literals, error paths, operation verbs, dead-only) | `linking.py` | semantic linking, contradiction detection |
| AI entailment (optional, budget-capped) | `ai_entailment.py` | AI-assisted semantic reasoning |
| independent citation validation, evidence grades A–D | `provenance.py` | citation validity ≠ support |
| line-level citation relevance (own tokeniser and vocabulary, separate from the linker) | `relevance.py` | a real line ≠ a relevant line |
| authorised runtime observations | `runtime.py` | runtime browser/API testing (authorisation + artifact required) |
| deterministic verdict | `verdict.py` | deterministic rules, abstention, human-review flags |

### Verdict rules (`verdict.py`)

A criterion is **satisfied** only if all hold: strong deterministic implementation evidence with a valid code
citation **whose cited lines are relevant** (below); production reachability proven (`reachable`/`entrypoint`); flag state none/enabled; a meaningful test
that exercises a linked symbol (executed-pass or meaningful-unexecuted) or an authorised passing runtime check; no
blocking/major defect in linked code; and the AI (if it ran) did not say partial/contradicted/insufficient.
`tests/test_verification_v3_invariants.py` enumerates all 36,000 combinations of these dimensions (relevance
included).

**Citation relevance** (`relevance.py`). Validity says a cited line exists; it does not say the line addresses the
criterion. Each cited line is re-read on its own and labelled `relevant` (carries a required value, the
criterion's operation, a rejection path for a negative criterion, or two of its words), `weak` (one word, or a
signature that only names the code) or `irrelevant` (imports, braces, logging, bare returns, dead lines, lines
outside the linked code, or nothing in common). A criterion's evidence is relevant only when its cited lines,
taken together, include body code (not just a signature) and show both *what* is done (operation, value or
rejection, always in code) and *to what* (a subject word). When a relevant test ran and passed, the subject may come
from that test: a policy that denies every non-admin never names "editors", but the test logs in as one. The
vocabulary is deliberately not shared with the linker, so the two readings can disagree. This is a deterministic
second reading, not a human judgement: its agreement with reviewers must be measured on the blind holdout.

**Evidence levels** (`verdict.criterion_evidence_level`, stored in `verdict_details_json`, returned by the API as
`evidence_level` and `criteria_evidence`, shown separately in the dashboard). They are not interchangeable and are
never presented as such:

| level | meaning |
|---|---|
| `runtime` | an authorised check of the running application produced the expected outcome |
| `executed_test` | a relevant test ran and passed against this revision |
| `test` | a meaningful test exists but no result shows it ran |
| `static` | relevant implementation was found; nothing was executed |
| `none` | no qualifying evidence |
| `unassessed` | produced by v1/v2, which do not grade evidence; advisory and unvalidated |

The level is part of how a `verified` is named everywhere it is shown — dashboard status, report (Markdown, PDF,
CSV `evidence_basis` column, client portal): "Verified (behaviour observed)" for `runtime`, "Verified (test
executed)" for `executed_test`, "Verified (implementation only)" for `test`/`static`, "Verified (evidence not
graded)" for v1/v2. The report's summary breaks the verified count down by basis, and its "Not verified" section
lists every implementation-only or ungraded approval and every requirement analysed on a partial repository view
(`repository_view`, also shown in the dashboard). Implementation verification is never presented as behavioural.

A requirement's level is its weakest mandatory criterion's. "Human review required" is shown separately, from
`needs_human_review`, and is not an evidence level. A non-critical requirement can still be `verified` at level
`test`; the dashboard says so ("Test found, not run") rather than presenting it like an executed test.

A requirement is **verified** only if every mandatory checkable criterion is satisfied, no stage failed, the diff is
complete, no change-wide blocking defect exists, and — for security-critical requirements — the evidence was
executed (test run or runtime). Unreachable/test-only code, production-disabled flags, failing tests and blocking
defects make it **contradicted**; unknown wiring or flag state with otherwise full evidence makes it
**inconclusive**; analysis failure makes it **blocked**; vague requirements are **unverifiable**.

### Role of the AI

The AI never decides. It sees only numbered linked code and tests, nonce-wrapped as untrusted data, and must quote
the lines it relies on; quotes not found verbatim are rejected and an unsupported "supported" is downgraded to
insufficient. Its output can only *withhold* a satisfied criterion. Cost is metered per call and capped per
verification (`VERIFICATION_V3_AI_BUDGET_USD`, default $0.25); AI failure is recorded and, when `ai_required`,
blocks approval. Default model `claude-opus-5-5` (`VERIFICATION_AI_MODEL`). AI is off by default.

### Human review

Unchanged from ADR-0007: `verdict_reviews` is append-only and written only by authenticated humans. v3 sets
`needs_human_review` with reasons (prompt injection found, derived criteria, AI disagreement, partial snapshot).

### Application wiring

- `VERIFICATION_ENGINE_VERSION=v3` makes v3 the primary engine (legacy status `blocked` is shown as
  `inconclusive`; the v3 status is kept in `verdict_details_json`). Every caller that produces a requirement
  verdict selects the engine through one path, `app/verification/engine_select.EngineRunner`: the dashboard
  re-verify (`POST /assurance/projects/{id}/verify`), the push re-verify worker, the MCP `submit_claim` tool and
  the PR/agent check (`POST /agent/assurance/check`). Before this, only the dashboard honoured the setting and the
  other three always ran v1. A v3 engine error is an explicit blocked/inconclusive result in all four; none falls
  back to another engine's approval. Callers that store verdicts also queue shadow runs for pilot workspaces; the PR check
  does not (its claims are not stored requirements).
- `VERIFICATION_V3_SHADOW=true` runs v3 after v1/v2, in a background job and only for the workspaces named in
  `VERIFICATION_V3_PILOT_WORKSPACES` (ADR-0015), and stores the result in `verification_shadow_results`
  (migration `b7e2c4d91a30`) with latency, AI cost and snapshot completeness. Nothing reads that table for
  customer-facing output.
- Repository context comes from `GitHubContextProvider` (read-only): one compare diff from the oldest to the newest
  commit and a snapshot of the repository at the newest commit. The whole repository is read from one GitHub
  tarball, in memory, when it is at most `VERIFICATION_V3_ARCHIVE_MAX_MB` (50) and holds at most
  `VERIFICATION_V3_FULL_SNAPSHOT_MAX_FILES` (5,000) source/test/config files; the snapshot is then complete, so a
  missing caller is a real absence. Otherwise up to `VERIFICATION_V3_MAX_CONTEXT_FILES` files are selected:
  all relevant files if they fit; else touched files, entry/registration files, configuration, manifests,
  related tests, files whose path names a changed module, then sibling files. Any failure ⇒ incomplete snapshot,
  never fabricated context. Archive entries that are links, absolute or `..` paths are ignored.
- `VERIFICATION_ENFORCEMENT` accepts only `advisory`; any other value fails at startup. GitHub PR checks remain
  unpublished/advisory. Enabling enforcement is a reviewed code change after the gates pass.
- Not yet switched: the background worker, MCP tool and PR agent check still call v1 (RC2-10). They should move to
  v3 only after shadow data has been reviewed.

## Evaluation

| suite | what it proves | where |
|---|---|---|
| module behaviour | each analyser on small repositories (wiring, flags, stubs, ineffective tests, dead code, operation coverage, injection, AI limits, runtime authorisation, citations, PHP gate dispatch) | `tests/test_verification_v3.py` |
| verdict invariants | exhaustive decision table, stage-failure safety | `tests/test_verification_v3_invariants.py` |
| integration | context loader, adapter, diff headers, advisory guard, shadow mode against Postgres, gate scorer | `tests/test_verification_v3_integration.py` |
| E2E protocol `v3-e2e-1` | per-class P/R/F1, false approvals (all / critical), abstention, independent citation re-check, entailment, latency per stage, AI cost, fault injection | `scripts/benchmark_v3.py` |
| blind holdout `v3-holdout-1` | the release gate | `evals/v3/holdout/README.md`, `scripts/v3_release_gate.py` |

### Results so far (all **NOT_RELEASE_GATE**)

| corpus | labels | agreement | false approvals | critical FA | verified precision | abstention |
|---|---|---|---|---|---|---|
| v1, legacy 100 | AI draft | 34% | 35/88 | 21/62 | 19% | — |
| v2 deterministic, legacy 100 | AI draft | 76% | 5/88 | 3/62 | — | — |
| v2, legacy held-out 33 | AI draft | 78.8% | 3/30 | 3/30 | 40% | — |
| **v3, legacy 100 (diff only)** | AI draft | 54% | **0/88** | **0/62** | n/a (0 verified) | 14/100 |
| **v3, legacy held-out 33** | AI draft | 51.5% | **0/30** | **0/30** | n/a | 5/33 |
| **v3, dev corpus 24 (with repository)** | designer (not independent) | 95.8% | **0/20** | **0/15** | 100% (3/3) | 4/24 |

Reading these honestly:

- Under the legacy input boundary (2–3 line fragments, no repository) v3 never proves reachability, so it never
  says `verified` (verified recall 0/12). That is the intended behaviour for that input, not a defect to tune
  away: the legacy cases cannot support `verified` without trusting narrative (RC2-11). Lower "agreement" than v2
  mostly reflects v2 agreeing by reading the narrative that the labels were written from.
- v3 also does not reproduce the labels' `contradicted` on legacy cases whose contradiction exists only in prose
  (3/32 recall); it reports `partial`/`missing` instead.
- The dev corpus was written by the engine's designer and labelled by them; it shows the mechanisms work on
  multi-file repositories, nothing more. The one disagreement (DEV-TS-01: CSV quoting expressed only as a regex,
  tests not executed) is left as a conservative miss rather than fitted.
- Relevance (added after the figures above): dev agreement unchanged at 23/24, 0/20 false approvals; every one of
  the 9 satisfied criteria has relevant evidence; 25 of 173 cited implementation lines are labelled irrelevant and
  69 weak. The two `verified` cases backed by executed tests report `executed_test`; the third reports `test`. The
  first version of the rule wrongly rejected two correct dev cases (a nouns-as-operations vocabulary, and a policy
  whose subject appears only in its passing test); both were fixed by general rules, described above.
- Fault injection: 0 `verified` across 336 (dev) and 1,400 (legacy) single-stage failures, the relevance,
  call-closure and API-wiring stages included.
- Call resolution (added after the figures above): import-aware resolution changed no benchmark result (dev 23/24,
  legacy 54%, 0 false approvals on both), but before it a test of a same-named function in another module was
  credited to the changed one (covered by `test_a_test_of_a_same_named_function_elsewhere_does_not_count`). The first run found that a
  failed dependency stage could still approve; fixed.
- Citations: 100% of emitted citations re-validate independently against the post-change files.
- Rules developed on tuning cases only; held-out legacy cases were run, never inspected (only aggregates reported).

### Release gates (must all pass on the blind holdout before enforcement)

0 critical false approvals with a 95% Wilson upper bound ≤ 5%; all false approvals ≤ 2% (upper bound ≤ 5%);
verified precision ≥ 0.95; verified recall ≥ 0.80 (so refusing to verify cannot pass); independently re-validated citations ≥ 0.99; every satisfied criterion has a valid
supporting citation; at least 95% of the criteria behind each `verified` judged by a reviewer, in a citation audit
done after the verdict labels are sealed and without the engine's own relevance labels, to be shown by the cited
lines; 0 verified under fault injection; ≥ 150 cases from ≥ 5 repositories never used in
development, with ≥ 40 labelled `verified` and ≥ 80 critical negatives (0/n gives a Wilson upper bound of
3.84/(n+3.84), so fewer than 73 can never reach 5%); two independent human reviewers, κ ≥ 0.6, disputes adjudicated. Predictions are produced from a frozen
engine commit before labels are sealed (`scripts/v3_release_gate.py predict → seal → audit-sheet → seal-audit → score`).
ADR-0012 adds gates that are enforced in code: a mandatory freeze on a clean tree, one engine across every prediction
run, attested and distinct reviewers, a valid manifest, ≥ 5 repositories, ≥ 3 languages, and no repository above
40% of the scored cases.

## Cost and latency

Deterministic pipeline: p50 6.6 ms / p95 11.3 ms per verification on the dev corpus (p50 0.9 ms on legacy
fragments), excluding GitHub fetches. AI stage, measured offline with a recording stub (no API calls): 1.2–1.5
calls per verification, ~430–960 input tokens per call (p95), ≈ $0.012–0.017 per verification at Opus 5.5
prices assuming ~400 output tokens; adaptive thinking can raise output, so budget up to ~$0.04. The per-verification
cap bounds it either way.

**Live measurement** (2026-12-16, dev corpus, `claude-opus-5-5`, run cap $1.00; report
[`engine-v3-dev-ai.md`](../benchmark/engine-v3-dev-ai.md)): 36 calls, 52,485 input / 7,541 output tokens,
**$0.361 total, $0.015 mean and $0.026 max per verification**, 0 API errors, 0 rejected quotes. Real input is
~1,460 tokens per call (system prompt and schema included), above the offline estimate. Latency with AI rises
to p50 5.9 s / p95 10.5 s per verification (deterministic stages stay under 15 ms). Outcome changes vs.
deterministic-only: false approvals still 0/20 (critical 0/15); one case (DEV-PY-13) moved from `inconclusive`
to `partial` because the AI judged a criterion insufficient — the AI withholding, never approving.

**Repository scale** (`scripts/perf_v3.py`, synthetic Python services, report
`docs/transformation/benchmark/engine-v3-scale.md`). The first run found two defects. Whole-repository analysis
was quadratic: 53 s for 1,008 files, nearly all in import resolution scanning every path for each import; a
path-suffix index fixed it (0.6 s). And selection missed the caller that wires a change whenever it sat outside
the changed folder, even in a 108-file repository under the 150-file budget, so a correctly wired feature came out
`inconclusive`. After the fixes, every run is correct (wired → `verified`, dead → never `verified`):

| repository files | full snapshot | peak memory | selected (150 files) |
|---|---|---|---|
| 108 | 0.07 s | 0.4 MB | complete (all fit) |
| 1,008 | 0.6 s | 4 MB | 0.17 s |
| 5,008 | 3.3 s | 22 MB | 0.3 s |
| 15,008 | 12.6 s | 65 MB | 0.8 s |

Above the 5,000-file default the loader falls back to selection, whose snapshot is incomplete: a dead change is
then `partial`/`inconclusive` rather than `contradicted`, never `verified`. The synthetic layout names callers after
their module, which suits the path-based selection rule; real repositories will not always do so, and the share
of real changes whose wiring is found under selection is unmeasured. Tarball download time is not included.

## Rollout

1. Deploy with defaults (v1 primary, shadow off) — no behaviour change.
2. Run the pilot for a few named workspaces, following `runbooks/pilot.md` (ADR-0015). Prepared, not started.
3. Assemble the blind holdout; freeze an engine commit; run the gate.
4. Only after the gate passes: a reviewed change permitting enforcement, then move worker/MCP/PR paths to v3.

## Rollback

- Behaviour: set `VERIFICATION_ENGINE_VERSION` to `v1`/`v2` and `VERIFICATION_V3_SHADOW=false`. No stored verdict
  needs rewriting; v3 rows remain as history with `engine_version` 3.x.
- Schema: `alembic downgrade a1d7e3b9c640` drops `verification_shadow_results` (nothing else reads it).
- Diff headers (RC2-12): reverting `format_file_patches` restores the old (headerless) storage format; existing
  consumers tolerate both.

## Known limitations

**Call resolution** (`reachability.CallResolver`, shared by reachability, the call closure and test linking). A
name used in a file resolves, in order, to: a definition in that file; the definition it imports (following
re-exports through `__init__.py` / `index.ts`); definitions in files it imports; for Go, its package directory;
and in Python/JS/TS nothing else for top-level functions, which need an import. What is left is matched by name
and marked ambiguous when more than one definition remains. Ambiguous links are never proof: a target reached
only through them is `unknown` (so `inconclusive`, not `verified`), and a test linked only through them does not
count. This removes the main way two same-named functions produced a false "reachable" or a misattributed test.

**Framework rules** (`reachability.py`, `frameworks.py`; `tests/test_verification_v3_frameworks.py`). A probe of
19 live/dead pairs found two false "live" results — a Next.js `route.ts` inside a private `_folder`, and FastAPI
handlers decorated on an `APIRouter` that was never mounted — and three false "dead" ones (root `middleware.ts`, a
Flask app created in `__init__.py`, an Express router mounted by inline `require`). Now: Next.js entry files are
recognised relative to the directory whose `package.json` depends on `next` (monorepos included), with route
groups allowed and private folders excluded; handlers on a FastAPI `APIRouter` / Flask `Blueprint` are live only
from the file that mounts that router (`include_router`, `register_blueprint`, nested routers followed), not from
importing it; a file that creates the application object (`FastAPI()`, `Flask()`, `express()`) is a root; inline
and dynamic `require()`/`import()` count as imports. All 29 cases pass.

**Snapshot completeness manifest** (`app/verification/v3/manifest.py`). Both snapshot loaders, the whole-repository archive and file-by-file selection, record a status for every path in the tree at the analysed revision:
- `included`, with sha256 and size;
- `not_fetched`, `too_large`, `binary` or `unreadable`: these are gaps;
- `excluded_vendor`, `unsupported_language` or `not_analysed`.

The snapshot is complete only when there are no gaps. `unsupported_language` files (C, Scala, Elixir, shell, SQL and others) do not make it incomplete but are reported, because calls from them are invisible.

Every verdict's `coverage.snapshot` records the revision, a digest over every (path, status, content hash), the counts, and up to 20 named gaps. That block is persisted in `verdict_details_json` for primary and shadow verdicts, so a verdict is tied to exactly the content it was computed from. The limitations name the missing files instead of only saying "partial".

Reading and hashing a 15,000-file, 31 MB archive takes about 0.9 s at a 34 MB peak; the digest takes 5 ms. No dev or legacy verdict changed, because their bundles carry no manifest; such bundles report `manifest: null`.

Not yet done:
- commit-addressed storage of snapshots and incremental indexing across revisions;
- monorepo package boundaries;
- carrying the manifest into holdout cases.

**Incremental indexing and a commit-addressed snapshot store.**
- `index_cache.py`: each file's symbol index is cached under sha256(indexer code version, path, role, language, text). An unchanged file is never parsed twice, within a push or across commits. Changing the indexer's code changes every key. Cached entries are returned as fresh copies, are held in memory only, and are bounded in bytes.
- `snapshot_store.py`: whole-repository snapshots are keyed by (installation, repository, full commit sha). They are immutable: different content for a stored commit raises an integrity error, and that verification is then treated as incomplete. One installation can never read another's snapshot. Entries expire after 10 minutes, are bounded in bytes, and are dropped when the GitHub App is uninstalled. File-by-file selections are never stored.

**Measured on a real repository** (this monorepo at real commits; `scripts/bench_real_repo.py`, results in `docs/transformation/benchmark/real-repo-phase2.json`):
- Across 8 consecutive API commits, 1–18 files were re-indexed per commit; 250–270 were reused. One 78-file commit re-indexed 78.
- Two hotspots were found and fixed with exactly equivalent code:
  - the test-to-route matcher rescanned every source line for every HTTP call a test made. It now builds a route table once per verification. On 359 real HTTP calls, the old and new matchers agree on all of them;
  - comment stripping now skips lines with no quote, `#` or `/`, and caches the rest. On 452,920 (line, language) pairs, old and new agree on all of them.
- A typical API commit went from 13–15 s to 1.3–1.8 s. A 1 MB whole-monorepo diff went from 133 s cold / 49 s warm to 23 s cold / 8 s warm; about 5 s of that is reachability, which is still open.
- No dev or legacy verdict changed.

**Monorepo package boundaries** (`packages.py`). A package is a directory with a build manifest, and each file belongs to its innermost package.
- **Import resolution.** `@/` and `~/` aliases resolve inside the importing package first. A path-suffix fallback prefers the importer's own package, and accepts another package's file only when it is the only one in the repository; several candidates are ambiguous, never "the shortest". On this monorepo, 170 of 3,532 imports (4.8%) used to resolve into the wrong app, e.g. `apps/admin` `@/lib/api` → `apps/web/src/lib/api.ts`. That is now 0, and all 3,532 still resolve.
- **Name-only matching.** Methods with an unknown receiver, unresolved alias imports, by-name languages and untyped class fallbacks are narrowed to the packages the caller can use: its own, its declared dependencies (package.json, pyproject.toml, go.mod and composer.json are read), and packages its files import by path.
- **When narrowing is skipped.** Narrowing applies only to a sealed package: its manifest could be read, and no relative import leaves it unresolved. pom.xml, Gradle, Cargo and Gemfile dependencies are not read, so those packages are never narrowed. If no candidate is visible, all are kept and all are ambiguous, so narrowing can never remove the only link.
- **Effect so far.** No dev or legacy verdict changed, and the framework probes are unchanged (0 wrong of 58).

**Django and Laravel** (same file and tests). A probe of 21 live/dead pairs found 7 wrong:
- **Django:** an app `urls.py` that nothing includes counted as live; a `@receiver` handler in a module that is never imported counted as live; a `management/commands/` command and a `MIDDLEWARE` class counted as dead.
- **Laravel:** an unrouted controller action and a custom action beside `Route::resource` counted as live (PHP methods were not attached to their class, and a class's references included every method body); a job class counted as live because a file imported it with `use`, though nothing dispatched it.

Now, on a complete repository view with a settings module:
- Django's own loading is modelled: dotted strings in settings (`ROOT_URLCONF`, `INSTALLED_APPS` with each app's `apps.py`/`models.py`/`admin.py`, `MIDDLEWARE`, backends and the like) are roots or entry symbols.
- A URLconf other than `ROOT_URLCONF` is live only through `include()`.
- `@receiver` handlers are live only when their module is imported.
- `management/commands/*.py` define commands.

On a partial view, every `urls.py` and receiver stays live, because an `include()` or import may sit outside the view.

In every language, import lines (`import … from`, `require`, PHP `use`) no longer count as a use of what they import, and PHP methods belong to their class, so a routed controller makes only its routed and conventional (resource) actions proven live; others read `unknown`.

All 21 cases pass and are tests, and the earlier 40 framework and typing cases still pass. Dev and legacy verdicts are unchanged case for case.

**NestJS, Spring Boot, Go and Nuxt** (P1; same file and tests). A probe of 16 live/dead pairs found 4 wrong.

The engine got these wrong:
- A Nest controller listed in no `@Module` counted as live, because declaring a class counted as using it.
- A Spring `@RestController` outside the packages `@SpringBootApplication` scans counted as live.
- A Nuxt `server/api` handler and an auto-imported composable counted as dead.

Now:
- **Declarations:** in every scanner language, a class declaration line no longer references the class. A method's own name on its declaration line is not a call to itself, which is what made `this.orders.refund()` inside a controller's `refund()` unresolvable.
- **Spring:** a component outside the scanned packages gets no entry from its annotations. This applies only on a complete view; on a partial view the scan base may be outside it.
- **Nuxt:** in a package that depends on `nuxt`, these count as loaded by Nuxt itself: `pages/`, `layouts/`, `middleware/`, `plugins/`, `app.vue`, and `server/api|routes|middleware|plugins`.
- **Nuxt auto-imports:** exported functions in `composables/`, `utils/` and `server/utils/` resolve without an import, within the same Nuxt app only.
- **Nuxt components:** a `.vue` file links to the `components/` files whose names it uses as tags.
- **Single-file components:** `.vue` and `.svelte` files are now indexed as source.

Go `net/http`/gin and Spring `@Scheduled` were already right.

All 16 cases are tests, as is a "declaring or importing is not using" check. The 61 earlier framework, Django/Laravel and typing cases still pass, and dev and legacy verdicts are unchanged case for case. Import resolution is now memoised per repository view, and the per-file and per-class symbol scans in reachability are grouped. At 3,000 modules a full-snapshot run takes about 10.5 s, down from about 14.6 s, measured on a loaded machine.

**Frontend → backend wiring** (`frameworks.analyse_api_wiring`). A relative API call in changed client code
(`fetch`, `axios`, `useSWR`, `$fetch`, ...) that no route in the repository serves is a blocking finding
(`dangling_api_call`), which contradicts the criterion it is linked to — the "button wired to nothing" case.
Routes are read from Next.js route handlers and `pages/api`, Express-style registrations, FastAPI/Flask
decorators, Django, Laravel and Rails; dynamic segments match anything, routes may sit under an unrecorded mount
prefix, and the method is compared only when both sides state it. It is raised only when the repository view is
complete, routes were recognised (or the app is Next.js, which serves its own API), and no configuration proxies
or rewrites the path; otherwise a limitation says the calls were not checked.

**Runtime-runner evidence** (`app/verification/runtime_evidence.py`, ADR-0009). Executed test results and
HTTP/browser observations from the isolated runner reach v3 for the exact commit being verified: test results
commit-wide, observations only for the requirement and criterion a check was linked to. Authorization and artifact
hashes are re-checked when the verdict is computed. Tests show a relevant executed test lifting a verdict to
"Verified (test executed)" only when the job ran on the verified commit and finished, and an authorized failing
check linked to a criterion contradicting a verdict that was otherwise `verified`. No runner fleet is provisioned
yet, so in production nothing reaches `runtime` or `executed_test` until one is.

**Method calls by receiver type** (`symbols.py` `receiver_types`, `CallResolver._typed`). The index records, for
each use of a member name, what the receiver is: a class (from a constructor assignment, a type annotation, an
injected constructor parameter — FastAPI `svc: OrderService`, NestJS `constructor(private orders: OrdersService)`,
Java/C# declarations, Go receivers and struct literals — or `self`/`this` and their typed attributes), a module
(a function call), or unknown. When every use of a name has a known receiver, the call resolves to the nearest
definition along that class's base chain; subclass overrides are ambiguous links (possible, not proven), and a
receiver type with no such method in the repository (a library type) gives only ambiguous links. Any unknown
receiver falls back to name matching. Two related corrections: a class's own references no longer include its
methods' bodies (each method has its own symbol, so every call in any method was also credited to the class), and
a reachable class makes all its methods live only when something outside the code may call them — a framework
base class, a dispatching decorator, a dunder or framework hook name. A plain repository class reached by
injection now has only its called methods proven live; the rest are `unknown`. A probe of 11 cases (Python
same-file classes, annotated and injected parameters, inheritance, typed `self` attributes, NestJS injection)
had 2 wrong after the typing alone — both from the two corrections above — and one from member names that are
keywords (`.export()`, `.delete()` were not recorded as calls); all 11 now pass and are tests. Dev and legacy
verdicts are unchanged case for case; full-repository analysis is about 10% slower (3,000 modules: 13.1 s →
14.6 s).

Still unresolved: a call whose receiver comes from a factory function, a collection or another call
(`get_service().export()`, `repos[0].save()`) is matched by name; dynamic dispatch by computed strings is not followed; HTTP test →
route linking is pattern-based; flag resolution covers common settings/env/config idioms only; the scanner for
non-Python languages is heuristic. All of these err towards `unknown` / `inconclusive`, never `verified`.
Relevance is lexical: a line can use the criterion's words and still be wrong (that is what tests, reachability and
the AI check are for), and an unusual identifier can make a right line look `weak`, which withholds approval. Its
precision against human relevance judgements is unmeasured.
