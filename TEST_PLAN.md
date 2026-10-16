# VeriSprint — End-to-End QA Test Plan

Branch: `qa/e2e-fixes`. Test/dev database only (local Postgres on :55432), no
production data or real third-party credentials touched.

Services (all via `.claude/launch.json`):
- API — FastAPI, http://localhost:58000
- web — customer dashboard (Next.js), http://localhost:53000
- admin — operator console (Next.js), http://localhost:53200
- marketing — public site (Next.js), http://localhost:53100

## Test credentials (dev DB only, passwords reset for this QA pass)

| Role | Email | Password | App |
|---|---|---|---|
| Super Admin | superadmin@verisprint.dev | QaTest!2026 | admin |
| Workspace Admin | wsadmin@example.com | QaTest!2026 | web (demo-org) |
| Manager | dev2@example.com | QaTest!2026 | web (demo-org) |
| Developer | qadev@example.com | QaTest!2026 | web (demo-org) |
| Client | qaclient@example.com | QaTest!2026 | web (demo-org) |

---

## Phase 1 — System map

- [x] Enumerate API routers (40 routers in `app/main.py`)
- [x] Enumerate web app pages (18 pages + portal + auth callback)
- [x] Enumerate admin app pages (13 pages)
- [x] Enumerate marketing app pages (covered in an earlier part of this session)
- [x] Run existing backend test suite as a baseline (98 passed)
- [x] Start all four services, confirm clean startup logs
- [x] Seed/reset known test credentials for every customer role + super admin

## Phase 2 — Browser testing (per app, per role)

### marketing (public, verified earlier this session)
- [x] All pages load, nav/footer links work, contact form → backend → admin Messages panel verified end-to-end

### web app — logged out
- [x] `/login` — valid login, invalid password (401, clear error) confirmed
- [x] Accessing a protected `(app)` route while logged out — does NOT redirect (per-page "sign in" prompt instead, by design); confirmed no real data leaks, but found & fixed a misleading error message (#11)
- [x] Password reset + invite business logic — tested at the router-function level with `send_email` mocked (no real email sent); anti-enumeration, token generation/validation/single-use, garbage-token rejection all verified — **#14**
- [x] `/auth/callback` — verified with a real token pair: missing-token error state, and successful token storage + redirect to `/dashboard` — **#16**. The backend `GET /auth/github/callback` endpoint's error handling (missing/invalid `code`) also verified — the actual GitHub login redirect itself still needs a real browser round trip.
- [x] `/portal/[token]` — browser-tested as a fully logged-out visitor with a valid token, a
      garbage token, an expired link, and a revoked link; correct states render, no console
      errors — **#12**

### web app — Developer role (qadev@example.com)
- [x] `/dashboard`, `/standup`, `/chat`, `/team`, `/sprints`, `/insights`, `/analytics`, `/multi-repo`, `/reviewers`, `/reports`, `/orphan-commits`, `/accuracy`, `/roi`, `/dev` — all load, console clean, empty/zero-data states read honestly
- [x] `/settings` — correctly restricted to own-account-relevant sections only — **bug found & fixed, #2**
- [x] `/dev` (Developer View) — acceptance-criteria add/save, re-check-for-drift, impact-map toggle all work; writes persist
- [x] Repo Chat — real Claude API call verified working (after resolving a test-environment-only env issue, #7); honestly declines to answer with no evidence rather than fabricating

### web app — Manager role (dev2@example.com)
- [x] `/settings` — same correct restriction as Developer, verified no regression from the Workspace-Admin-only sections

### web app — Workspace Admin role (wsadmin@example.com)
- [x] `/settings` — full access: Team invite/role-change, Billing, Integrations, SSO/SCIM, MCP token, all correctly visible — also found & fixed #3 (Client-role badge display)
- [ ] `/subscribe`, `/dev` gating — not separately exercised beyond what Settings covers

### admin app — logged out
- [x] Accessing a `(dashboard)` route while logged out → correctly redirects to `/login`

### admin app — Super Admin (superadmin@verisprint.dev)
- [x] `/` Overview, `/workspaces` + detail page, `/users` (search/filter verified), `/messages`, `/metrics`, `/revenue` (bug found & fixed, #9), `/pricing` (bug found & fixed, #10), `/flags` (toggle verified), `/audit` (confirmed captures real actions), `/errors` (Mark Resolved verified)
- [x] Impersonate Session — verified real JWT with `impersonated_by` claim, correctly audited

## Phase 3 — Integration / external-organization surfaces

- [x] `POST /contact` — public lead form, verified end-to-end earlier this session (including the new `demo_request` reason)
- [x] GitHub App webhook receiver — signature validation (valid/invalid/missing signature), malformed-payload job isolation — **#6**
- [x] MCP server (`/mcp/mcp`) — the literal "external org queries data via API key" surface; driven with the real `mcp` client library, valid/invalid token, cross-tenant isolation — **#13**
- [x] Rate limiting on `/auth/login` and `/admin/auth/login` — **#13**
- [ ] Slack slash command endpoint (`app/routers/slack.py`) — confirmed `SLACK_BOT_TOKEN`/`SLACK_SIGNING_SECRET` are genuinely empty in this dev `.env` (app correctly returns 501); not a code path I can exercise without real Slack app credentials
- [x] SCIM provisioning (`app/routers/scim.py`) — **bug found & fixed, #15**: deactivation silently no-op'd for Okta's real deprovisioning payload format. Create/list/get/patch/delete all verified with real curl requests as an IdP would send them.
- [ ] SSO / SSO config (`app/routers/sso.py`, `sso_config.py`) — UI confirmed reachable via Settings for Workspace Admin; `OIDC_ISSUER`/`OIDC_CLIENT_ID`/`OIDC_CLIENT_SECRET` genuinely empty in this dev `.env`, so the real OIDC redirect flow isn't exercisable here
- [x] Client Portal (`app/routers/client_portal.py` + `apps/web`'s `/portal/[token]` page) — **bug found & fixed, #12**: was completely unreachable without a customer login token, defeating its entire purpose. Verified fixed via curl (zero auth headers) and browser-tested the real frontend page as a fully logged-out visitor — valid/garbage/expired/revoked token cases all render correctly, no console errors beyond a confirmed tooling artifact.
- [x] Billing webhooks (Stripe/Paystack signature validation) — **#16**: both correctly fail safe when unconfigured (confirmed `STRIPE_SECRET_KEY`/`STRIPE_WEBHOOK_SECRET` genuinely empty in this dev `.env`); read Paystack's real HMAC-SHA512 verification code, uses constant-time `hmac.compare_digest`
- [x] Idempotency / duplicate-request handling beyond DB unique constraints — **#17**: empirically tested `ingest_push`'s SHA-based dedup (1 commit in, 1 commit out after a duplicate call), code-reviewed `ingest_pull_request`'s upsert-by-number pattern and all billing webhook handlers (pure field-assignment, never accumulation). No bugs found.

## Phase 4/5 — Fixes & gaps

See `TEST_REPORT.md` for the full list (17 numbered findings: 10 fixed — including finding #1,
resolved per a product decision to keep the 2-day trial and correct the marketing copy — 6
verified-working-as-designed, 1 investigated and found not to be a product bug).

## Phase 6 — Final clean pass

- [x] Re-run backend test suite — 106 passed (98 pre-existing + 8 new regression tests across 3 fixes)
- [x] Re-run `tsc`/`eslint` across all three frontend apps — 0 errors in all three (was non-zero
      in web and admin before this pass; marketing was already clean from earlier this session)
- [x] Console/network check across every re-touched page
