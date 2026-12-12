# Release candidate report (Phase 7)

**Release status: NOT READY.** Mandatory gates remain blocked (list at the end).
No canary or production deploy has been made, and none will be without your
explicit approval.

- Candidate commit: `d245c88b657884b64e0fe810df090b66b77155b3` on branch `claude/verisprint-2` (local, not pushed).
- Checked on: 2026-12-11, on an exact export of that commit (`git archive`),
  not the working tree.
- Scope frozen at this commit; the only later commits are documentation.

## Gates run on the exact commit

| Gate | Result |
|---|---|
| API lint (CI rule set) | pass |
| API security lint (ruff bandit rules `S`, `S101` ignored after review) | pass |
| API types (mypy, 136 files) | pass |
| API tests | **307 passed** |
| Engine eval gate (false accept ≤ 5%, not-done recall ≥ 90%, exact ≥ 85%) | pass (author-labelled set; independent set still awaits your labels) |
| Web: typecheck, lint, unit tests | pass, **107** tests |
| Admin: typecheck, lint, unit tests | pass, **18** tests |
| Marketing: typecheck, lint, unit tests | pass, **17** tests |
| Browser E2E (production build, real API, Postgres, Redis) | **15/15**, three consecutive runs (~35 s each) |
| Route inventory | 213 routes (`inventory-generated.md`) |

Note: the shared local Python environment has the repo's API installed in
editable mode, so the exact-commit run sets `PYTHONPATH` to the export to make
sure the export's code is the one tested (one test otherwise loaded a module
from the working tree).

## Security review

| Check | Result |
|---|---|
| Secret scan, all files at the commit (gitleaks 8.30, default rules) | no leaks. Two fake fixture keys in API tests are allowlisted by exact value and path only (`.gitleaks.toml`) |
| Secret scan, every commit on the branch (`main..d245c88`) | no leaks |
| Working directory (untracked) | hits only in the local `apps/api/.env` (gitignored, never committed) and Next.js's own generated preview keys in server-only build manifests; none in browser bundles |
| Python dependencies: production lockfile (83 packages), installed test env (94) | no known vulnerabilities (pip-audit) |
| npm production dependencies: web, admin, marketing | 0 vulnerabilities |
| SAST (ruff `S`) | 11 hits, all reviewed: 7 `assert`s narrow types after foreign-key lookups (none guards authorization); 3 "passwords" are a URL and the literal `bearer`; 1 "bind all interfaces" is a check that rejects `0.0.0.0`. Marked inline |
| Prior "40-check attack suite" | **not found** in this repo or its branches; not claimed as run |
| DAST against staging | **not run** (no staging) |

New CI workflow `security-scan.yml` runs gitleaks on full history, the security
lint and pip-audit on every PR. It has **not run on GitHub yet** (branch not
pushed).

Threat model and findings: `threat-model.md`, traceability "Security findings".

## Migration and rollback rehearsal

On a throwaway local database (`verisprint_rehearsal_test`, dropped afterwards):

| Step | Result |
|---|---|
| Empty → release head (`b4d8f2a6c1e3`, 39 revisions) | ok, 2.7 s |
| Seed realistic data (2 workspaces, 6 users, repos, commits, projects, requirements, subscription) | ok |
| Roll back to `main`'s schema head (`e2f7a9c31d44`), 12 revisions down | ok, 0.8 s; every pre-existing table kept all rows |
| Upgrade again over that data | ok, 1.0 s; row counts unchanged |

Downgrades drop the tables this release adds, with their data. Take a backup
before any rollback.

## Backup and restore rehearsal (A19, local only)

| Step | Result |
|---|---|
| `pg_dump -Fc` | 0.3 s, 224 KB |
| First restore as the app role | **partial failure**: pgvector can't be created by the app role, so 11 tables with vector columns were not restored while the others were; a sample row count looked fine. Fixed in the runbook (create the extension first, compare every table) |
| Restore with the runbook | exit 0, no errors, 0.4 s; all **56** tables' row counts identical to the source; schema at head |
| App against the restored copy | health ok; seeded owner signs in and reads their project; another tenant's project 403 |

Steps: `runbooks/backup-restore.md`. RPO and RTO are **not measured**: this was
a laptop with seed data, and no backup schedule exists yet.

## Load test (local, indicative only)

ApacheBench against one uvicorn worker on a laptop, local Postgres and Redis,
seeded data. All requests 2xx.

| Endpoint | Requests / concurrency | Throughput | p50 | p95 | p99 |
|---|---|---|---|---|---|
| `GET /health` | 2000 / 50 | 2142 req/s | 22 ms | 29 ms | 37 ms |
| `GET /auth/me` | 1000 / 20 | 991 req/s | 19 ms | 26 ms | 85 ms |
| `GET /assurance/projects/{id}` | 500 / 20 | 264 req/s | 67 ms | 100 ms | 231 ms |
| `GET /assurance/projects/{id}` | 500 / 50 | 253 req/s | 184 ms | 270 ms | 282 ms |

Not a capacity figure: production hardware, worker count, data size and
network differ. A staging load test is still needed for SLOs.

## Accessibility (A22)

axe-core WCAG 2.2 A/AA checks in the browser E2E suite on: sign-in (completed
with the keyboard alone), dashboard, assurance, reports, billing, settings,
team, the client area, plus the assurance page at phone width (375 px, no
sideways scrolling). Fixed on the way:

- `--text-dim` text was 4.42:1 against the light panels (needs 4.5:1); now 5.0:1 or better.
- 30 form fields across settings, assurance, dashboard, sprints, standup and
  team had a visible label not tied to the field, so screen readers announced
  no name (axe "critical").
- The quick-jump button's spoken name didn't contain its visible text.

Automated checks catch only part of WCAG. A manual screen-reader pass and the
remaining pages (operator console, marketing) are still to do.

## Monitoring

- `/health` (liveness) and `/health/ready` (database) work; tested that a
  database outage returns 503 on readiness while liveness stays 200, with no
  infrastructure details in the response.
- Unhandled errors return a generic 500 with an error ID and are recorded in
  the operator error log; tested that the exception text doesn't reach the caller.
- Queue depth is sampled into system metrics (operator Metrics page).
- Sentry is optional and **not configured**. No external uptime monitor or
  alerting is configured.

## Blocked mandatory gates (why this is NOT READY)

| Gate | Blocker | Owner action |
|---|---|---|
| Engine benchmark on the independent set (P3-BENCH) | 100 drafted cases await human labels | Label `evals/independent` |
| Sandboxed runner: A03, A05 runtime proof, A13, PR sandbox tests | No isolated runner or staging | Provide staging infrastructure |
| Email delivery (A06): invites, resets, billing and client emails | No Resend credentials | Provide email sender and domain |
| Payment provider sandbox (A17 provider side) | No Stripe/Paystack test keys | Provide test keys |
| Backup restore with measured RPO/RTO (A19) | No staging, no backup schedule | Staging + backup policy |
| GitHub check publishing | No GitHub App installation to test | Install the App on a test repo |
| Staging DAST and load test | No staging | Provide staging |
| Canary release | Needs your explicit approval; not requested | Approve when the above pass |
| 5 paid pilots, contribution margin | No live payment or email path | After the above |

Rollback triggers for an eventual canary (from the release plan): security
breach, data corruption, material error increase, billing mismatch. Never a
destructive database rollback.
