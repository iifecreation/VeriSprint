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
| Client | qaclient@example.com | QaTest!2026 | web (demo-org, portal access TBD) |

---

## Phase 1 — System map

- [x] Enumerate API routers (40 routers in `app/main.py`)
- [x] Enumerate web app pages (18 pages + portal + auth callback)
- [x] Enumerate admin app pages (13 pages)
- [x] Enumerate marketing app pages (already covered in a prior QA pass this session)
- [x] Run existing backend test suite as a baseline (98 passed)
- [x] Start all four services, confirm clean startup logs
- [x] Seed/reset known test credentials for every customer role + super admin

## Phase 2 — Browser testing (per app, per role)

### marketing (public, already verified in a separate session pass)
- [x] All pages load, nav/footer links work, contact form → backend → admin Messages panel verified end-to-end

### web app — logged out
- [ ] `/` redirects or shows landing appropriately
- [x] `/login` — valid login, invalid password (401, correct error shown) confirmed
- [ ] `/forgot-password` — request reset (valid + unknown email, same response either way)
- [ ] `/reset-password` — invalid/expired token handling
- [ ] `/accept-invite` — invalid/expired token handling
- [ ] Accessing any `(app)` route while logged out → redirected to login
- [ ] `/auth/callback` — GitHub OAuth callback handling (cannot fully drive real GitHub OAuth; check failure/edge handling)
- [ ] `/portal/[token]` — invalid token handling

### web app — Developer role (qadev@example.com)
- [ ] `/dashboard` loads, widgets render, no console errors
- [ ] `/standup` — auto-drafted standup, edit, submit
- [ ] `/chat` — AI Repo Chat, ask a question, citations render
- [ ] `/team` — read-only team view permissions
- [ ] `/sprints` — sprint view
- [x] `/settings` — only own-account settings available (no billing/team admin) — **bug found & fixed, see TEST_REPORT.md #2**
- [ ] Confirm Developer cannot reach Workspace-Admin-only actions (billing, invite, role change)

### web app — Manager role (dev2@example.com)
- [ ] `/dashboard`, `/insights`, `/analytics`, `/accuracy`, `/roi`, `/reports`, `/reviewers`, `/audit`, `/multi-repo`, `/orphan-commits` all load
- [ ] Full read access confirmed, no billing/user-management access

### web app — Workspace Admin role (wsadmin@example.com)
- [ ] All Manager-level pages
- [x] `/settings` — team invite, role change, integrations, billing-adjacent config — verified no regression after fixing #2; also found & fixed #3 (Client-role badge)
- [ ] `/subscribe` — plan/billing flow (test mode only)
- [ ] `/dev` — dev-only page, confirm gating

### admin app — logged out
- [ ] `/login` — valid/invalid credentials
- [ ] `/forgot-password`
- [ ] Any `(dashboard)` route redirects to login when logged out

### admin app — Super Admin (superadmin@verisprint.dev)
- [ ] `/` dashboard overview loads
- [ ] `/workspaces` list + `/workspaces/[id]` detail
- [ ] `/users` list, search/filter
- [ ] `/messages` — contact messages panel (already exercised this session; re-verify with new filter/stat card)
- [ ] `/metrics`, `/revenue`, `/pricing`, `/flags`, `/errors`, `/audit`

## Phase 3 — Integration / external-organization surfaces

- [ ] `POST /contact` — public lead form endpoint (already verified end-to-end this session)
- [ ] GitHub App webhook receiver (`app/routers/github_app.py`) — signature validation, payload handling, invalid signature rejected
- [ ] Slack slash command endpoint (`app/routers/slack.py`) — auth, payload parsing, channel resolution
- [ ] SCIM provisioning (`app/routers/scim.py`) — token auth, user CRUD, invalid token rejected
- [ ] SSO / SSO config (`app/routers/sso.py`, `sso_config.py`)
- [ ] MCP config / token endpoint (`app/routers/mcp_config.py`) — the literal "external org queries our data via API key" surface
- [ ] Client Portal (`app/routers/client_portal.py`) — token-based read-only access for an external client
- [ ] Billing webhooks (Stripe/Paystack, in `app/routers/billing.py`) — signature validation
- [ ] Rate limiting on public endpoints (contact, auth)
- [ ] Idempotency / duplicate-request handling where applicable

## Phase 4/5 — Fixes & gaps

Logged in `TEST_REPORT.md` as found, not here.

## Phase 6 — Final clean pass

- [ ] Re-run backend test suite
- [ ] Re-run `tsc`/`eslint` across all three frontend apps
- [ ] Console/network check across all re-touched pages
