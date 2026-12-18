# Implementation matrix (audit, 2026-12-17)

Branch `claude/verisprint-verification-reliability-7add77` at `89710c7` plus uncommitted work (runtime runner from
`b365cf4` applied, engine v3, holdout tooling). Statuses below describe that working tree.

**Validation levels.**
- **Unit/integration:** automated tests in this repository.
- **Experimental:** a corpus written or labelled by the engine's developers, or synthetic probes.
- **Live:** exercised against a real external service or infrastructure.
- **Independent:** a blind holdout labelled by two human reviewers.

Nothing below is independently validated. Nothing is production-ready. `VERIFICATION_ENFORCEMENT` is `advisory`
for every engine.

## Checks run for this audit

| Check | Command (from the app folder) | Result |
|---|---|---|
| API tests | `pytest -q` | 627 passed |
| API types | `mypy app` | clean, 186 files |
| API lint, CI gate | `ruff check app tests --select E9,F63,F7,F82,F401,F841,S110` | clean |
| API security lint, CI gate | `ruff check app --select S --ignore S101` | **was failing (2)**, fixed, clean |
| API dependency check | `pip check` | clean |
| CI eval harness | `python -m app.eval_harness --max-false-accept-rate 0.05 ...` | passes |
| Migrations | `alembic upgrade head`; recent revisions down to `f9c4d1e8b205` and back up; `alembic check` | **drift found**, fixed, clean |
| Full downgrade to base | `alembic downgrade base` | **fails** at `601673efb4f8` (see weaknesses) |
| Web (`apps/web`) | `npm run typecheck`, `lint`, `vitest run`, `build` | all pass, 113 tests; build type-checks |
| Admin (`apps/admin`) | same | all pass, 19 tests |
| Marketing (`apps/marketing`) | same | all pass, 18 tests |

The "frontend layout type errors" do not reproduce in this tree. All three apps typecheck, and their production
builds (which run TypeScript and do not set `ignoreBuildErrors`) succeed.

The 300 findings under the full local ruff configuration are style findings outside the CI gates (128 UP017,
86 I001, and others). The candidates for real bugs were checked:
- the B023 loop-variable closure in `billing_reconcile.py` is called within the same iteration;
- the ISC004 findings in `app/` are intended single strings.

### Defects fixed during the audit

1. **JUnit DTD guard bypass (security).** `runtime_runner/evidence.py` refused `<!DOCTYPE` and `<!ENTITY` by
   byte search, so the same declaration encoded as UTF-16 or UTF-32 passed and its entities were expanded. A
   repository's test output could use this for entity-expansion attacks against the evidence parser. Reports
   are now parsed in one expat pass that refuses any document type, entity or external entity declaration in
   every encoding, building the tree itself. Tests: `test_junit_refuses_dtds_in_any_encoding` (6 cases) and
   `test_junit_in_utf16_without_a_dtd_is_still_read`.
2. **CI security lint failing.**
   - S314: fixed by item 1.
   - S104: the production-URL check now uses `ipaddress` and also rejects `::`, `::1` and other loopback
     addresses. Tests cover `0.0.0.0`, `[::]`, `[::1]` and `127.0.0.1`.
3. **Schema drift.** `verdict_reviews.created_at` and `verification_shadow_results.created_at` were created as
   timezone-naive `timestamp`; every other table uses `timestamptz`. Their values came back without an offset,
   so a browser read them as local time. Migration `e7c3b5a9d214` converts both from the session time zone.
   The models now declare the check and unique constraints that the migrations create.
   `tests/test_schema_drift.py` fails on any future model/migration disagreement.

## Matrix

| Area | Status | Validation | Notes |
|---|---|---|---|
| **Engine baselines** v1, v2 | Implemented | Unit | Frozen reports and `tests/test_engine_baselines_frozen.py` |
| **Engine v3 pipeline**: decomposition, symbol index, reachability, linking, citation relevance, verdict, evidence levels | Implemented | Unit; experimental | Dev corpus (24 cases, designer-written): 0.958, 0/20 false approvals. Legacy (100 cases, AI-draft labels): 54%, 0/88 false approvals. Fault injection: 0 verified under fault. None of this is independent. |
| Evidence separation (runtime > executed test > test > static) | Implemented | Unit | Unexecuted tests never raise a verdict above static evidence |
| AI judge may only withhold approval | Implemented | Unit; one live exploratory run ($0.36) | Prompt-injection, fabricated-claim and untrusted-input tests in `test_verification_v3*.py` |
| Python analysis | Implemented | Unit; experimental | Real AST: imports, aliases, classes, `self` attribute types, decorators |
| JS/TS, PHP, Java/Kotlin, Go, Ruby analysis | Partial | Unit; experimental | Line scanner with brace matching, not a parser. Receiver typing covers TS/Java/Kotlin/Go. PHP gets class membership only. |
| **Framework rules** | Partial | Experimental (77 synthetic live/dead probes) | Next.js, React, Express, FastAPI, Flask, Django, Laravel, NestJS, Spring, Go net/http/gin, Nuxt. No real-repository validation. Limits are in ADR-0008. |
| Frontend → backend wiring (`dangling_api_call`) | Implemented | Experimental | Literal URLs only, and only on a complete snapshot |
| Receiver typing / dependency injection | Partial | Experimental | Constructors, annotations, constructor injection. **Missing:** factory returns, collections, dynamic registration. |
| **Repository snapshot** | Partial | Unit; real-repository measurements (this monorepo) | Whole tarball or selected files. Per-file completeness manifest (included with sha256, not fetched, too large, binary, unreadable, vendor, unsupported language, not analysed); its revision and digest are stored with every v3 verdict. Content-addressed per-file index cache (only changed files re-parsed: 1–18 per commit on real history). Commit-addressed, immutable, tenant-keyed in-memory snapshot store. Monorepo package boundaries: imports resolve within the importing package (cross-app mis-resolutions on this repository: 170 → 0); name-only matching is narrowed to visible packages when the package is sealed. **Missing:** a durable store shared across workers; JVM/Cargo/Ruby dependency reading; reachability cost on very large diffs (~5 s at 1 MB). |
| Engine selection: dashboard verify, push worker, MCP `submit_claim`, PR agent check | Implemented | Integration tests | One `EngineRunner` path. Default engine is v1. Rollback is the `VERIFICATION_ENGINE_VERSION` environment variable. Shadow v3 rows are recorded. |
| Shared versioned verification contract | Partial | Unit | `engine_version` and `verdict_details_json` are stored per verdict, but there is no published, versioned schema of the details payload. |
| GitHub App PR advisory check | Implemented | Unit/integration only | **Not live-tested** with a real installation |
| Dashboard reports (assurance page) | Implemented | Unit (vitest) | Shows engine version and details. Not browser-tested against a running API in this audit. |
| Human review of verdicts | Implemented | Integration tests | Append-only, RBAC and tenant tests |
| **Runtime runner**: job API, state machine, HMAC + mTLS remote driver, egress allowlist, limits, artifact hashing, JUnit/HAR/Playwright evidence, retention and erasure | Implemented (control plane) | Unit/integration against a fake driver; attack tests | Phase 4 fixed three defects: a VM holding a checkout token could be leaked when a dispatch reply was lost (now torn down by an API-chosen id); runner events could flood the audit log or carry tokens (now capped, size-limited and redacted); disguised loopback runner URLs were accepted. A fleet conformance check (probe jobs plus host-side cross-checks) now exists and gates enabling `remote`. **Missing:** the isolated fleet itself (microVMs), dependency install, service orchestration, temporary databases, live Playwright runs, and a conformance run against a real fleet. Blocked on infrastructure. |
| Runtime evidence into verdicts | Implemented | Integration tests | Bound to commit, job, live confirmed target and recorded artifact hash |
| **Application-wide inventory** (routes, pages, jobs, models, migrations, env vars, feature flags, integrations, tests, CI) for customer repositories | Partial (library + script; not exposed) | Unit (fixtures per framework); real-repository self-check against the running code | `app/verification/v3/inventory.py`, ADR-0010. Never executes repository code. Routes and pages are graded runtime > executed_test > test > none from supplied evidence only. On this monorepo: API routes precision 219/219, recall 219/223 (the 4 missed are FastAPI's built-in docs routes); jobs 33/33; pages 66/66; migrations 48/48; feature flags 25/25. Surfaced 126 untested routes, 30 env vars declared nowhere, 1 SDK declared but unused. **Missing:** roles/RBAC, forms and UI actions, navigation; an API endpoint and UI with tenant/RBAC tests; executed/runtime levels for customer code need the runner fleet. |
| **Evidence integrity**: executed-result attribution, input manifests, verdict seals, append-only verdict tables | Implemented (advisory) | Unit and database tests; benchmark verdict-neutrality check | ADR-0011. Executed results credit exactly one test case (name and file); ambiguous results credit none; passed-and-failed on one commit is flaky, never passing (previously name-only, last result wins). Every v3 verdict stores a manifest of its inputs (hashes only) and a seal (HMAC-SHA256 with `VERIFICATION_SEAL_KEY`, else SHA-256), checked by `scripts/verify_verdict_seals.py`; the database refuses UPDATE on stored verdicts. **Missing:** external anchoring of seals; proof that CI-reported results are genuine; verdicts written before this change are unsealed. |
| **Verdict contract and integrations** | Implemented (contract); live checks partly failing | Cross-surface database test; read-only live check | ADR-0013. API, overview, reports, review queue, MCP and alerts share one versioned definition of coverage (verified / total), review needs and latest verdict. Live on development credentials: GitHub App authentication, webhook delivery and the Resend key work. **Open configuration faults:** GitHub App lacks pull request write access and two event subscriptions; `EMAIL_FROM` uses an unregistered domain. **Not tested:** live repository read, email delivery. Stripe on hold. |
| **Blind holdout** workflow | Implemented (tooling) | Unit; rehearsal on a scratch repository; contamination guard | Builder, packets, label checks, adjudication, seal, citation audit, score, end-to-end rehearsal. Phase 7 (ADR-0012) enforces in code what was only written in the protocol: a freeze on a clean engine tree, a log of every prediction run (one engine only), reviewer and adjudicator attestations of no AI labelling and no engine work, schema validation, identical-notes detection, repository/language/share gates, and a test that no development code names the holdout. **No cases or labels exist**: blocked on ≥ 5 licensed repositories, a curator, two human reviewers and an adjudicator. |
| **Cost and performance** | Implemented; AI cost estimated, not measured | Unit and database tests; real commits of this repository; synthetic scale test | ADR-0014. A run analyses a change once for all requirements: 10 requirements on an 890 KB diff fall from 58 s to 4.4 s with identical verdicts. Evidence no longer depends on the process hash seed. AI calls are priced by model, start only if their worst case fits the verification and monthly budgets, are reused for identical questions, and are recorded for dashboard, push, MCP and agent/PR checks. **Missing:** a paid measurement of AI cost per criterion; production-hardware timings; a dollar cap on commit analysis; a shared cross-worker cache. |
| **Production pilot** | Prepared, **not started**; not ready to start | Unit and database tests; local rehearsal with a real queue and worker, GitHub stubbed | ADR-0015, `runbooks/pilot.md`. Engine v3 can run for named workspaces only, in a background job that cannot change, delay or charge for customer verdicts; switching it off drops queued work; a report applies stop rules and cannot approve; a read-only readiness check lists what is missing. **Missing:** a staging environment; fixes to the GitHub App and sender domain; seal key and alerting; a restored backup; participants' agreement; a named person on call; the owner's approval. No real repository has been through the pilot. |
| Email (Resend) | Implemented (client) | Unit | **No credentials**, so not live-tested |
| Stripe | Implemented (client) | Unit | **On hold**. Disabled until explicitly authorised. |
| Staging, DAST, load, backup/restore RPO/RTO, accessibility in browser, alerting | Partial | Local only | See `release-candidate.md`: no staging environment |

## Open weaknesses found by this audit

- **Downgrade to base fails.** `alembic downgrade base` stops at `601673efb4f8`, whose downgrade restores
  `users.github_login NOT NULL` while users without a GitHub login exist. Alembic ran it in one transaction, so
  the database rolled back intact. The rollback procedure is one revision at a time from head; recent revisions
  (`f9c4d1e8b205` → head) cycle cleanly.
- **Engine: passive criteria.** "An invalid code is rejected" is classed as not checkable: the checkability rule
  knows only present-tense verbs ("rejects"), so passive criteria ("is rejected", "are blocked") read as vague.
  Found by the holdout rehearsal; not yet fixed.
- **Engine: code-like literals.** Values like `SAVE10` are not extracted as required literals, so citations can
  skip the line that decides the criterion and relevance stays "weak". Found by the holdout rehearsal; not yet
  fixed.
- **Engine: non-Python parsing.** Analysis outside Python uses a line scanner, not a parser.
