# QA: end-to-end pass across marketing, web, admin, and API

## Summary

A system-wide QA pass across all four services (marketing, web, admin, API) — browser-driven
testing of every reachable page across every role, plus integration testing of the external-facing
surfaces (GitHub webhook, MCP server, contact form, rate limiting, billing webhooks, SCIM, the
Client Portal) using real clients, not mocks, against a local dev database only. No production
data or real third-party credentials were touched.

17 findings total: 10 real bugs found and fixed with verification (including a product decision
on finding #1 — see below), 6 verified-working-as-designed, and 1 investigated and found to be a
test-environment artifact rather than an application bug. Full detail, repro steps, and fixes for
every finding are in [`TEST_REPORT.md`](TEST_REPORT.md); the testing checklist is in
[`TEST_PLAN.md`](TEST_PLAN.md).

## Fixes (by finding number)

- **#1** — Marketing promised an indefinite Free tier; the backend only grants a real 2-day trial.
  **Decision: keep the 2-day trial, correct the marketing copy** (not a paywall-logic change).
  Fixed every place that promised "no time limit" / "indefinitely" across the homepage, pricing
  page, Terms of Service §4, and the demo/platform/features pages.
- **#2** — web app Settings page crashed for non-Workspace-Admin roles (unconditional fetches to
  admin-only endpoints returned 403 and threw).
- **#3** — Client-role teammates displayed with the wrong role label, risking accidental
  promotion.
- **#4 [SECURITY]** — Admin console shipped a hardcoded super-admin password
  (`OperatorPass123!`) in every build, including production. Gated to non-production builds.
- **#5** — Pre-existing `react-hooks/immutability` ESLint error in `settings` and `subscribe`
  pages (`window.location.href =` → `.assign()`).
- **#9** — Admin Revenue panel showed "0 tenants" for the FREE plan tier no matter how many free
  workspaces existed (summed dollars instead of counting tenants).
- **#10** — Admin Pricing Catalog's Save button was permanently disabled for any tier that had
  never been priced before, blocking first-time pricing of a new self-serve tier.
- **#11** — web app's `RepoPicker` showed a misleading "Couldn't reach the API" error for a plain
  logged-out visit instead of a sign-in prompt.
- **#12 [significant]** — Client Proof-of-Work Portal was completely unreachable by its own target
  audience: a router-level auth dependency wrongly gated the one explicitly-public route. Fixed,
  verified with zero auth headers via curl, and browser-tested as a fully logged-out visitor
  (valid/garbage/expired/revoked token states).
- **#15 [significant]** — SCIM deprovisioning silently no-op'd for Okta's actual deactivation
  payload format (complex-value-without-path PATCH op), so an admin removing someone in Okta would
  see no error and wrongly believe VeriSprint access was revoked too.

Also verified with no fix needed (#6, #8, #13, #14, #16, #17): GitHub webhook signature
validation and job isolation; the admin login's DB-outage error handling; rate limiting and the
MCP server's external-org integration surface; password reset / team-invite anti-enumeration and
single-use tokens; billing webhook signature handling (Stripe/Paystack) and the GitHub OAuth
callback; and idempotency / duplicate-delivery handling beyond DB unique constraints (GitHub
webhook redelivery dedup, billing webhook field-assignment semantics).

Investigated, not a bug (#7): Repo Chat and other LLM-backed endpoints appeared to silently fail —
root-caused to `ANTHROPIC_BASE_URL` pollution in my own sandbox shell, not application code.
Re-verified in this pass with the var confirmed unset: standup generation, confidence scoring, and
Repo Chat all return real model output from real API calls.

## Tests added

Backend suite went from 98 → 106 passing. New regression tests (HTTP-level, via `httpx` +
`ASGITransport` against the live app, not just direct function calls — necessary because two of
the bugs lived specifically in the request-routing layer):

- `apps/api/tests/test_admin_revenue.py` — finding #9 (plan-tier tenant counts vs. dollar sums)
- `apps/api/tests/test_client_portal.py` — 4 tests for finding #12
- `apps/api/tests/test_scim.py` — 3 tests for finding #15

All three frontend apps (web, admin, marketing) are lint-clean (`eslint`) and typecheck-clean
(`tsc --noEmit`); web and admin had pre-existing lint errors before this pass, now fixed.

## What was NOT tested

- **Slack slash commands** (`app/routers/slack.py`) — `SLACK_BOT_TOKEN` / `SLACK_SIGNING_SECRET`
  are genuinely empty in this dev `.env` (confirmed via `GET /slack/events` returning the app's own
  correct `501`, not assumed); no real Slack app credentials available to drive this for real.
- **The real SSO/OIDC redirect** (`app/routers/sso.py`, `sso_config.py`) — `OIDC_ISSUER` /
  `OIDC_CLIENT_ID` / `OIDC_CLIENT_SECRET` are likewise empty; the UI path to it was confirmed
  reachable, but the actual IdP round trip needs real credentials.

Everything else originally flagged as a gap — the GitHub OAuth callback and both billing webhook
endpoints — is covered as far as safely possible without a real browser login or real Stripe/
Paystack money moving (finding #16).

## Credentials that need rotation

Operational follow-up, not a code issue:

- **GitHub App client secret and private key** — accidentally printed in full (not just length)
  into this session's tool output by a redaction-regex mistake during testing. Rotate in GitHub's
  App settings and wherever they're deployed, regardless of perceived exposure risk.
- **`OperatorPass123!`** — the admin console's former hardcoded dev-autofill password (#4). Rotate
  if it has ever been used outside a local dev build.
- **`QaTest!2026`** — the password this QA pass set on `superadmin@verisprint.dev`,
  `wsadmin@example.com`, `dev2@example.com`, and the newly created `qadev@example.com` /
  `qaclient@example.com`. Rotate or delete those accounts if any of them exist on a shared or
  persistent (non-local) database.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
