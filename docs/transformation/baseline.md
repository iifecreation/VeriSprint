# Phase 0 baseline report

| | |
|---|---|
| Date | 2026-12-10 |
| Branch | `claude/verisprint-2` (built on `claude/fix-ci` = PR #7, which is built on `main` @ `e2501ea`) |
| Baseline commit tested | `cc9f85d` (main + CI fixes only; no 2.0 changes yet) |
| Environment | Local macOS. Python 3.12 venv installed fresh from `pyproject.toml` (same as CI). Isolated Postgres 16 + pgvector and Redis 7 in Docker project `verisprint-audit` (ports 55532/56479). Owner's dev database not touched. Node 22, `npm ci` in a clean copy of the repo. |
| Live integrations used | None in this phase. No GitHub, Stripe, Paystack, Resend, Jira, Linear, Slack or Anthropic calls were made. |

## 1. Baseline test results

| Suite | Command | Result |
|---|---|---|
| API dependency check | `pip check` | pass |
| API lint (CI rules) | `ruff check app tests --select E9,F63,F7,F82,F401,F841,S110` | pass |
| API types | `mypy app` | pass, 121 files (after PR #7; 6 errors on `main`) |
| API migrations | `alembic upgrade head` on empty DB | pass (28 revisions) |
| API tests | `pytest -q` | **177 passed**, 0 failed |
| Engine eval gate | `python -m app.eval_harness --max-false-accept-rate 0.05 --min-not-done-recall 0.90 --min-exact-accuracy 0.85` | pass: 30 cases, 29/30 exact, 0 false accepts. **See finding E1: this gate does not measure the real engine.** |
| Web | `npm ci && npm audit --omit=dev --audit-level=high && npm run typecheck && npm run lint && npm test && npm run build` | all pass, **59 tests** |
| Admin | same | all pass, **9 tests** |
| Marketing | same | all pass, **15 tests** |
| GitHub CI on `main` | Actions history | **Red on every run since at least 2026-12-06.** Fixed by PR #7 (all 4 checks green on the PR). |

The previous report claimed "142 API and 76 frontend tests". Current counts are higher (177 / 83) because 15 assurance commits landed on `main` after that report. The earlier numbers are therefore not comparable and were not re-asserted.

## 2. Previous audit fixes (commits 54b23a8 / e40b958, merged in PR #6)

Each claim was re-checked against the code on this branch, not taken from the report. "Present" means the code is there; behaviour is covered by the named test where one exists.

| ID | Reported fix | Status on branch | Behavioural evidence |
|---|---|---|---|
| F01 | LLM truncation/refusal detection (`stop_reason`) | present | code review; no automated test (gap → R01) |
| F02 | `max_tokens` default 16000 | present | code review |
| F03 | Repo chat `[E#]` citation mapping | present | no automated test (gap → R04) |
| F04 | `test_missing` penalty only without `TEST_ADDED` | present | `test_core_workflows.py` formula tests |
| F05 | Evidence formula blended with claim-match review | present | `test_confidence_blends_evidence_with_claim_match_review` |
| F06 | `compute_confidence` survives deleted ticket | present | code review |
| F07/F08 | Ticket create / status / sync enqueue scoring | present | ticket-sync test asserts `compute_confidence` |
| F09/F10 | Installation repo discovery + history backfill jobs | present, registered in worker | verified live in previous session; no automated test of the GitHub calls |
| F11 | Free trial analyses only the first repo | present | `test_free_trial_only_analyzes_first_repo_paid_plans_all`. **Not atomic under concurrency (R08 open).** |
| F12 | Trial default 30 days | present (`Field(default=30, alias="TRIAL_DAYS")`) | config + copy grep |
| F13 | `python -m app.cli create-operator` | present | now tested, audited and enrolls MFA (R07, Phase 1) |
| F14/F15 | Erase requires typed account login; releases installation ID | present | `test_operator_erase_requires_typed_account_name` |
| F16 | Repo-scoped audit events get workspace | present | `test_repo_scoped_system_audit_events_get_their_workspace` |
| F17 | Price must be > 0 | present | schema validation |
| F18 | Real gateway status on revenue page | present | code review |
| F19 | Classifier word-boundary matching | present | code review |
| F20 | Safe Markdown rendering (no `dangerouslySetInnerHTML`) | present | no XSS payload test (gap → R18) |
| F21 | Competitor comparisons removed | **REGRESSED.** Jellyfish/LinearB/GitClear/Swarmia/Allstacks are back in `marketing/src/app/page.tsx:548`, a Swarmia column in `platform/page.tsx:75-110`, and `platform/team-intelligence/page.tsx:82`. | grep |
| F22 | No "2-day trial" copy | present | grep |
| F23 | Checkout hides plans without provider IDs | present | `billing.test.tsx` |

## 3. Branch and PR reconciliation

| Branch | Ahead of main | Behind main | Disposition |
|---|---|---|---|
| `claude/fix-ci` (PR #7) | 1 | 0 | Open, CI green. Must merge first; this branch is built on it. |
| `claude/app-qa-e2e-testing-a9f509` (PR #5) | 4 | 103 | Open, stale. Contains security work **not on main** (see below). Do not merge or cherry-pick blindly; port item by item onto current code with tests. |
| `assurance-pivot` (local) | 0 | 8 | Fully merged. No action. |
| `qa/e2e-fixes` | 0 | 75 | Fully merged. No action. |
| `platform-architecture` | 0 | 99 | Fully merged. No action. |

PR #5 items, checked one by one against `main`:

| PR #5 item | On main? | Plan |
|---|---|---|
| SCIM and MCP bearer tokens stored hashed (migration `b7e3d1a9c4f2`) | **No.** Both stored and compared in plaintext (`models.py:179`, `models.py:924`, `scim.py:37`, `mcp_server.py:68`, `assurance.py:1278`). | **Ported** (S1, fresh migration `a9d4e7c2b1f3`). |
| `hardening.py` (request size limits, security middleware) | No | **Ported, re-written onto current code** (`app/hardening.py`): 1 MB body limit with per-route exceptions (GitHub webhook 25 MB, agent check 8.5 MB); JSON-API CSP, COOP, Permissions-Policy, `no-store` on auth/admin/billing paths; HSTS now on every production-like env (was exact `ENV=production`, so staging got none); production refuses a reused JWT/session secret, the dev DB password and non-https/localhost base URLs (URL check in API and worker only, so migrations still run). Not ported: `TrustedHostMiddleware`/`ALLOWED_HOSTS` (needs the real hostnames, Phase 7). The SSRF helper led to finding S7. |
| Next.js `proxy.ts` CSP with nonces (web, admin) | No (static headers only in `next.config.ts`) | **Ported** (`src/proxy.ts`, `src/lib/csp.ts`; root layouts render per request). Verified on production builds: every server-rendered script carries the per-request nonce, React hydrates, parser-inserted `<script>` and inline handlers are blocked (both ran under the old `'unsafe-inline'` policy). Marketing keeps its static CSP (static site, no sessions) plus the missing headers. |
| Auth rate-limit and session changes | Partly; needs diff review | Phase 1. |
| Seeded feature-flag rows migration | No | Phase 2 (needed so hidden modules have explicit rows). |
| Dockerfiles for web/admin/marketing, `deploy/` (Oracle + Cloudflare + Caddy) | No | Phase 7 input. Review before use; spec says not to assume it is safe. |
| 30-day trial copy | Superseded by PR #6 | None. |

## 4. Findings

Severity: **critical** = false verification result, data leak, or auth bypass; **high** = security weakness or spec-blocking gap; **medium** = correctness or honesty; **low** = hygiene.

| ID | Severity | Finding | Evidence | Phase |
|---|---|---|---|---|
| E1 | **critical** | Requirement verifier approves claims from commit messages and file names alone. A commit titled "Implement Stripe checkout payments with webhook confirmation and tests" touching `app/payments/stripe_checkout.py` and `tests/test_stripe_checkout.py`, with no evidence items and no diff content, returns **`verified`, score 78**. Fails A02. | Probe in this report §5; `assurance.py:154-200` (token overlap) | 1 (safety guard), 3 (rebuild) |
| E2 | high | The eval gate in CI measures only the deterministic matcher on 30 self-authored cases whose "evidence" is pre-written text. It never exercises diff reading or the LLM. Labels and engine share an author. Spec requires ≥100 independently labelled cases with held-out repos. | `app/eval_harness.py`, `evals/dataset.json` | 3 |
| S1 | high | SCIM and MCP/agent bearer tokens stored and compared in plaintext. A database read leaks working credentials. | see §3 | 1 |
| S2 | high | `POST /assurance/agent/check` skips `require_active_access` (trial/paywall) that all other assurance routes use, has no rate limit, and loads every commit, ticket and evidence row of the repo per call. Billing bypass + resource exhaustion. | `assurance.py:95-96, 1262-1310` | 1 |
| S3 | medium | `/docs`, `/redoc`, `/openapi.json` served in every environment, including production. | `main.py` (no `docs_url` gating) | 1 |
| S4 | medium | Milestone approval decisions can be recorded by any internal user. Spec reserves this for a Reviewer role, and the role does not exist. | `assurance.py:1224-1259`; `UserRole` has 4 values | 1/4 |
| S5 | medium | Role model is `workspace_admin, manager, developer, client`. Spec requires owner, admin, engineer, reviewer, client, viewer, plus scoped service accounts. | `models.py:45-59` | 1 |
| T1 | medium | 28 of 45 tables carry no `workspace_id`; tenant scope relies on joins through `repo_id`. Spec requires workspace ID on every tenant-owned record. | `inventory-generated.md` table section | 1-3 (additive migration plan) |
| C1 | medium | Competitor comparisons reintroduced on marketing site (F21). Fails R16. | §2 | 2 **Fixed (Phase 2):** competitor names removed (FAQ, `/platform` table rewritten vs. the status quo, team-intelligence subtitle); unmeasured "450ms webhook SLA" removed; a marketing test fails if a competitor is named again. |
| C2 | medium | `pr_autoroute` exposes a `pr_policy_auto_approve` flag. Spec forbids automatic approval. | `feature_flags` usage | 2 **Fixed (Phase 2):** the approve path and its GitHub call are deleted; the flag is retired (never resolves on, operator console refuses with 409); marketing no longer claims auto-approval. |
| C3 | low | Per-person productivity ranking (`contributions`) reachable in product. Spec: retire from default product. | inventory | 2 **Fixed (Phase 2):** `ai_contribution_tracker` seeded off and its nav link hidden unless enabled; data kept. |
| S6 | ~~medium~~ **retracted** | Originally reported as "SSO `client_secret` stored in plaintext". **Wrong**: `routers/sso_config.py` encrypts it with Fernet (`app/auth/secrets_crypto.py`) on save and `sso_client.py` decrypts on use; the finding came from reading the model only. Real residual risks: (a) rows saved before encryption existed stay plaintext until re-saved; (b) without `ENCRYPTION_KEY` the key is derived from `SESSION_SECRET`, so rotating `SESSION_SECRET` makes stored secrets undecryptable. Operational rule: always set `ENCRYPTION_KEY` in staging/production and never rotate `SESSION_SECRET` without re-encrypting. | `secrets_crypto.py` | runbook |
| S7 | high | **New, fixed.** SSRF via per-workspace SSO issuer: a workspace admin could save any issuer URL, and the unauthenticated `/sso/login` route then fetched `<issuer>/.well-known/openid-configuration` server-side, and POSTed the client secret to whatever `token_endpoint` the document named, with no address check (e.g. `169.254.169.254`). Now every server-side SSO fetch requires https and a public address (checked on save and again at fetch), redirects are not followed. | `sso_client.py`, `sso_config.py` | 1 |
| O1 | high | No staging environment, no backup/restore evidence, no load test, no observability verification. | none exist in repo | 1/7 |

## 5. Reproduction for E1

```bash
cd apps/api && JWT_SECRET=<any 32+ chars> python - <<'EOF'
from types import SimpleNamespace as N
from app.assurance import verify_requirement_against_evidence
req = N(title="Stripe checkout payments",
        description="Customers pay for subscriptions with Stripe checkout and webhook confirmation",
        category="billing", acceptance_criteria=None)
c = N(sha="a"*40, id=1, committed_at=None, linked_ticket_key=None,
      message="Implement Stripe checkout payments with webhook confirmation and tests",
      touched_file_paths=["app/payments/stripe_checkout.py", "tests/test_stripe_checkout.py"])
r = verify_requirement_against_evidence(req, [c], [], [])
print(r.status, r.score)   # baseline output: verified 78
EOF
```

## 6. Credentials and access needed for live verification (blocked until provided)

| Integration | What is needed | Blocks |
|---|---|---|
| GitHub App | App ID, private key, webhook secret; permissions: Checks **write**, Contents read, Metadata read, Pull requests read; events: push, pull_request, pull_request_review, deployment_status, installation, installation_repositories | VS-01, VS-04 check runs, VS-06, A10, A11 |
| Anthropic | API key for staging, with a spend limit | Live engine runs, cost benchmark |
| Resend (or other email) | API key + verified sending domain (SPF/DKIM) | Email verification, invites, resets (VS-01, R10 reauth) |
| Stripe | Test-mode secret key, webhook secret, Price IDs per plan; later live keys | VS-09, A17, R14 |
| Paystack | Test secret key, plan codes | VS-09 (if used) |
| Jira / Linear | OAuth app credentials | VS-02 sync |
| Staging host | A staging server or account separate from production, with its own database and keys | Runtime auditor, DAST, smoke tests, A13, A19 |
| Object storage | Bucket + credentials for encrypted evidence artifacts | VS-03 evidence artifacts, report exports |

## Re-verification on `99b0bcf` (2026-12-15, local macOS, isolated pgvector:pg16 + redis:7)

| Suite | Result |
|---|---|
| `pip check`, `ruff` (CI rules) | pass |
| `mypy app` | **7 errors found** (regression after the Phase 0 baseline); fixed, now clean on 137 files |
| `alembic upgrade head` on empty DB | pass |
| `pytest -q` | 337 passed. One teardown error in `test_portal_drops_unsafe_branding_saved_before_validation` (test left dirty ORM state); fixed in the test, re-run 337 passed, 0 errors |
| Engine eval harness | pass (see finding E1: does not measure the real engine) |
| Web / Admin / Marketing | typecheck, lint, tests pass: 112 / 19 / 24 tests |
| F21 competitor names | no longer present in marketing source (only the banned-word test regex) |

Local venv was stale (Python 3.14, missing `reportlab`); CI uses 3.12. Blocked gates listed above are unchanged: no live GitHub, email, payment, staging or runner access was available.
