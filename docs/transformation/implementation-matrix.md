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
| **Repository snapshot** | Partial | Unit; synthetic perf | Whole tarball or selected files. **Per-file completeness manifest implemented in this phase**: included with sha256, plus not fetched, too large, binary, unreadable, vendor, unsupported language and not analysed. The manifest digest and revision are persisted with every v3 verdict, and gaps are named in limitations. **Missing:** commit-addressed snapshot storage, incremental indexing, monorepo package boundaries. |
| Engine selection: dashboard verify, push worker, MCP `submit_claim`, PR agent check | Implemented | Integration tests | One `EngineRunner` path. Default engine is v1. Rollback is the `VERIFICATION_ENGINE_VERSION` environment variable. Shadow v3 rows are recorded. |
| Shared versioned verification contract | Partial | Unit | `engine_version` and `verdict_details_json` are stored per verdict, but there is no published, versioned schema of the details payload. |
| GitHub App PR advisory check | Implemented | Unit/integration only | **Not live-tested** with a real installation |
| Dashboard reports (assurance page) | Implemented | Unit (vitest) | Shows engine version and details. Not browser-tested against a running API in this audit. |
| Human review of verdicts | Implemented | Integration tests | Append-only, RBAC and tenant tests |
| **Runtime runner**: job API, state machine, HMAC + mTLS remote driver, egress allowlist, limits, artifact hashing, JUnit/HAR/Playwright evidence, retention and erasure | Implemented (control plane) | Unit/integration against a fake driver | **Missing:** the isolated fleet itself (microVMs or containers), dependency install, service orchestration, temporary databases, live Playwright runs, and live isolation/security tests. Blocked on infrastructure. |
| Runtime evidence into verdicts | Implemented | Integration tests | Bound to commit, job, live confirmed target and recorded artifact hash |
| **Application-wide inventory** (pages, forms, endpoints, roles, jobs, flags, navigation) for customer repositories | Missing | — | `scripts/generate_inventory.py` documents VeriSprint itself, not customer applications |
| **Blind holdout** workflow | Implemented | Unit; rehearsal on a scratch repository | Builder, packets, label checks, adjudication, seal, citation audit, score, and an end-to-end rehearsal. **No cases or labels exist**: blocked on repositories and two human reviewers. |
| Cost and performance | Partial | Synthetic | `perf_v3.py` on generated repositories: about 10.5 s full snapshot at 3,000 modules. No real-repository, token-per-criterion or p95-cost measurement. |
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
