# ADR-0010: Application-wide inventory of a customer repository

- **Status:** Accepted (library and measurement script implemented; not exposed through the API or UI)
- **Date:** 2026-12-17
- **Related:** ADR-0008 (engine v3: evidence levels, snapshot manifest), ADR-0009 (runtime runner: the only
  source of `executed_test` and `runtime` evidence for customer code)

## Context

Engine v3 verifies one requirement against one change. It looks only at what the requirement names, so it cannot
answer the question a reviewer asks first about an unfamiliar application: *what does this application contain, and
which parts of it has anything actually exercised?* The product brief asks for an inventory of "apps, packages,
routes, pages, roles, jobs, integrations, migrations, feature flags, environment variables, UI actions and existing
tests" (`docs/VeriSprint_2/00_MASTER_PROMPT.md`). The engine pipeline description (`02_ENGINE_AND_ARCHITECTURE.md`,
step 2) asks for the same inventory as an engine stage.

`scripts/generate_inventory.py` already exists, but it documents VeriSprint itself by importing the running FastAPI
app. It cannot be used on a customer repository, because that would mean executing their code.

The wording of Phase 5 in the transformation brief could not be recovered when this work was done. This ADR uses the
product documents above as the specification and records that interpretation.

## Decision

`app/verification/v3/inventory.py` adds `build_inventory(snapshot, test_runs=None, runtime=None)`. It reads the same
`RepoSnapshot` the engine reads, through the same loaders, manifest and file roles, and never executes repository
code. It returns:

| Kind | Found by | Notes |
|---|---|---|
| `route` | the engine's route table (`frameworks.located_routes`), plus `@router.get("")` | Filters out matches that are not registrations: HTTP-client calls (`client.get(...)`, axios), Python routes in string literals and docstrings, decorators not attached to a function. Joins a FastAPI/Flask router's own `prefix=` (read across multi-line constructors). `path_certain` is false when the repository mounts routers under a further prefix, or the router object is unknown. |
| `page` | file-system routing: Next.js app and pages routers, Nuxt, SvelteKit | Route groups `(x)` and parallel slots `@x` are dropped; `_app`, `_document` and `api/` are not pages. |
| `job` | Celery/arq/APScheduler, Spring `@Scheduled`, Laravel `ShouldQueue`, Rails ActiveJob, Sidekiq, BullMQ/node-cron/agenda | arq entries are unwrapped to the function they name (`func(run, max_tries=1)` → `run`; `cast(Any, wrap("x")(sweep))` → `sweep`). |
| `model` | SQLAlchemy/Flask-SQLAlchemy/Django, SQLModel `table=True`, ActiveRecord, Eloquent, `@Entity`/`@Table`/`@Document` | `.prisma`, `.sql` and `.graphql` schemas are not read; a limitation says how many such files were skipped. |
| `migration` | path conventions over the **full path listing** (Alembic, Django, Rails, Laravel, Prisma, Flyway, Knex/TypeORM) | Complete even when file contents were not fetched. |
| `env_var` | reads (`os.getenv`, `os.environ[...]`, `process.env.X`, `import.meta.env.X`, `System.getenv`, `ENV[...]`, Pydantic `alias=` in `BaseSettings` files) | Gap when a variable is read but declared in no env template (`.env.example`, `.env.production.example`, …), compose file, or deploy config. |
| `feature_flag` | the engine's own flag guards (`flags._GUARDS`) and flag-helper calls with a literal key (`require_feature_flag("x")`, `is_feature_enabled(db, key="x")`, `useFeatureFlag('x')`) | Production state comes from the engine's resolver (`flags._resolve`). A flag checked through a runtime helper is `unresolved` unless a production configuration file sets it: a default in UI code is not its production value. |
| `integration` | known SDKs declared in manifests (Stripe, Resend, SendGrid, AWS, Sentry, OpenAI, Anthropic, GitHub, PostHog, …) | `used_in` lists files with a real import statement for the package or its import name (`PyGithub` → `github`, `sentry-sdk` → `sentry_sdk`). Gap when an SDK is declared but never imported. |
| `test_file`, `ci` | test roles with case counts; CI config paths | Gap when there is no CI configuration. |

**Evidence for routes and pages.** Each is graded with the same ladder as the engine, and never above what was
supplied:

- `runtime`: an observation that `runtime.admit` accepts (authorized target, and an artifact for a pass) hit the path;
- `executed_test`: a supplied test run (JUnit from CI or from the runner) of a test that requests the path, matched
  by test name **and** file;
- `test`: a test requests the path, but no execution result was supplied;
- `none`: nothing in the repository requests it.

A failing run or failing runtime observation still counts as evidence and is reported under `gaps.failing`. Matching
is exact (segment by segment, with parameters as wildcards) when the full path is certain. Otherwise it is a suffix
match, and the evidence says `path_match: suffix`.

**Completeness.** The output carries the snapshot manifest's revision and digest. When the snapshot is partial,
the limitations say every count is a lower bound and name the files that were not analysed.

**What the inventory is not.** Every item is a pattern-based candidate, not proof that the part works. `test`
evidence means only that a test sends a request to the path. The inventory produces no verdict and does not feed
verdicts.

## Changes to shared engine code (verdict-neutral, verified)

Three defects found while measuring were in code the engine shares, and are fixed there:

1. `lang.role_of`: `changelog.py`, `license.ts` and similar code files were classed as documentation by name. These
   names are now documentation only when the file has no programming language.
2. `lang.role_of`: code in a `docs/` folder inside an application source tree (`src/app/docs/page.tsx` serves
   `/docs`) was classed as documentation, so the engine never read it. A `docs/` folder under `src/`, `app/`,
   `pages/` or `routes/` now holds source. A top-level `docs/` folder is still documentation.
3. `lang.role_of` / `flags`: env templates with two suffixes (`.env.production.example`) were classed as `other` and
   never read. Every `.env*` file is now config, and templates are added to the flag resolver's **non-production**
   list, so a template can never count as the production value of a flag.

The flag resolver also gained a prefilter that skips files containing no variant of the key. It cannot change the
result, because every pattern it applies needs a key variant on the line.

After these changes, development and legacy benchmark verdicts are identical to the committed baselines (0 changed),
fault injection still yields 0 verified, and the probe sets are 0 wrong of 58.

## Measurement on a real repository

`scripts/inventory_repo.py <repo> <out.json> --self-check` reads HEAD exactly as production does (`git archive` →
`_read_tar`). With `--self-check` it compares the result with ground truth that does not come from the inventory's
patterns: routes FastAPI actually serves, arq's registered functions and cron jobs, and page and migration files from
`git ls-files`. On this monorepo (commit `5a371344ef38`, 766 files, snapshot complete), the report is
`docs/transformation/benchmark/inventory-phase5.json`:

| Kind | Result |
|---|---|
| API routes | precision 219/219, recall 219/223. The 4 missed are FastAPI's built-in `/docs`, `/docs/oauth2-redirect`, `/redoc`, `/openapi.json`, which no code declares. |
| Background jobs | 33/33, no extras |
| Next.js pages | 66/66, no extras |
| Alembic migrations | 48/48 |
| Feature flags | the 25 flags the API checks through `require_feature_flag`/`is_feature_enabled`, no extras; all `unresolved` (stored in the database) |

The first measurement was far worse: 380 "routes" at 1% precision, wrapper names reported as jobs, and fixture
strings reported as routes and flags. Every fix above came from a specific wrong item, and the fixture tests now pin
each one.

Findings about this repository that the inventory surfaced: 126 of 219 API routes and 51 of 66 pages are not
requested by any test; 30 environment variables are read in code but declared in no env template or deploy config
(e.g. `VERIFICATION_ENFORCEMENT`, `RUNTIME_RUNNER_DRIVER`, `BILLING_GRACE_DAYS`, which all have code defaults); and
`posthog-js` is declared but never imported by application code. Run time is 1.3–3.7 s on a loaded machine.

## Consequences and limits

- Pattern-based. Frameworks and styles the patterns do not know are missing, not wrong: Django class-based URL
  includes, Express routers mounted under a prefix (`path_certain` false), GraphQL resolvers, RPC handlers, tRPC.
- Not yet covered from the brief's list: **roles** (RBAC), **forms / UI actions**, **navigation**. Roles need a
  per-framework model of authorization dependencies. UI actions need component analysis, or the runner's browser
  sessions.
- `executed_test` and `runtime` levels need execution evidence that, for customer repositories, only the runner
  (ADR-0009) or the customer's CI JUnit upload can supply. The runner fleet is not provisioned, so customer inventories
  will show `test`/`none` until then.
- Not exposed. Exposing it means a tenant-scoped endpoint that loads a full snapshot through `GitHubContextProvider`,
  with RBAC and tenant-isolation tests, plus a UI.

## Rollback

The module is additive. Nothing in the verdict path imports `inventory.py`, so deleting it and its test and script
removes the feature. The three role fixes can be reverted independently in `lang.py`/`flags.py`. Each was verified
verdict-neutral on both benchmark corpora, so reverting them only restores the earlier blind spots.
