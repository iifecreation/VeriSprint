# VeriSprint — E2E QA Report

Branch: `qa/e2e-fixes`.

## Summary

A system-wide QA pass across all four services (marketing, web, admin, API) — browser-driven
testing of every reachable page across every role, plus integration testing of the external-facing
surfaces (GitHub webhook, MCP server, contact form, rate limiting) using real clients, not mocks.

This was not literally every button in every combination of every state — that's weeks of work for
a team, not one pass — but every page was loaded and exercised per role, every write action tested
produced a real, verified effect, and the surfaces most likely to hide real bugs (role-based access
control, cross-tenant isolation, the external integration endpoints) got the deepest attention.

**17 numbered findings**: 10 real bugs found and fixed with verification (including finding #1,
resolved per your decision to keep the 2-day trial and correct the marketing copy instead of
changing the paywall logic), 6 verified-working-as-designed (worth documenting because I went
looking for a bug and didn't find one), and 1 investigated and found not to be a product bug at all
(finding #7 — a test-environment artifact in my own sandbox, not application code).

Of the 10 fixes, one is a genuine
**security fix** (#4 — a hardcoded super-admin password shipping in the admin console's production
bundle), two are **role-based-access-control bugs** in the web app's Settings page (#2, #3) that
either crashed the page for non-admins or risked silently promoting a Client-role account, one is a
**data-integrity bug** in the admin Revenue panel (#9) that made it look like VeriSprint's own FREE
tier had zero customers no matter how many it actually had, and two are external-integration bugs
that would only ever surface in front of a real customer's real IdP or client, never in normal
internal use — the Client Proof-of-Work Portal (#12) was completely unreachable by anyone outside
engineering, since the whole point is a client with **no VeriSprint account at all**; and SCIM
deprovisioning (#15) silently no-op'd for Okta's actual deactivation payload, so an admin removing
someone in Okta would see no error and reasonably — wrongly — believe VeriSprint access was revoked
too.

Both frontend apps (web, admin) had non-zero `eslint` errors before this pass (10 and 1
respectively, all the same pre-existing `react-hooks/set-state-in-effect` pattern plus one
unescaped-entity); all three frontend apps (web, admin, marketing) are now lint-clean. The backend
test suite went from 98 to 106 passing tests — a regression test for finding #9 (confirmed to fail
against the pre-fix code with the exact observed symptom), 4 for finding #12, and 3 for finding #15.
Findings #12 and #15 needed real HTTP-level tests (httpx against the live ASGI app) rather than the
direct-router-function-call style every other test in the suite uses — both bugs lived specifically
in request routing/parsing, the one layer a direct call bypasses entirely.

What's genuinely verified end-to-end, not just "the code looks right": the marketing
contact/demo-request form all the way into the admin Messages panel; GitHub webhook signature
validation with real HMAC signatures; the MCP server driven by the real `mcp` Python client library
(valid token, invalid token, and — the property that matters most — cross-tenant data isolation);
rate limiting on both login endpoints; the admin's error-observability pipeline (a real API 404
showing up correctly in the Errors panel, Mark Resolved working, the Compliance Audit trail
capturing real privileged actions including Impersonate Session with a traceable JWT claim); and
the Pricing Catalog change flowing live from the admin UI through to the public `/pricing-plans`
endpoint; password reset and team-invite (real token generated, used, and correctly invalidated
after one use, with the real outgoing email mocked rather than actually sent through the live
Resend API — no real email went to any address); the Client Portal, now that it's fixed, driven
with zero auth headers exactly as an external client would reach it; and SCIM provisioning, driven
with real curl requests matching an actual IdP's wire format, including Okta's specific
deactivation payload (the thing that turned out to be broken).

What's explicitly **not** covered in this pass (see TEST_PLAN.md's unchecked items): Slack slash
commands and SSO's real OIDC redirect. `SLACK_BOT_TOKEN`/`SLACK_SIGNING_SECRET` and
`OIDC_ISSUER`/`OIDC_CLIENT_ID`/`OIDC_CLIENT_SECRET` are genuinely empty in this dev `.env` —
confirmed via `GET /slack/events` returning the app's own correct `501 "Slack is not configured"`
response, not just assumed. Unlike finding #7 (which turned out to be *my own* sandbox polluting a
var that should have been empty), these are honest gaps: nothing to test against without real
third-party app credentials, which I don't have and shouldn't fabricate. The GitHub OAuth callback
and both billing webhook endpoints *are* covered as far as safely possible without a real browser
login or real Stripe/Paystack money moving — see finding #16.

## Bugs found and fixed

### 1. [FIXED — per your decision] Marketing promised an indefinite free tier; backend only grants a 2-day trial

- **Where**: [`apps/api/app/billing_access.py`](apps/api/app/billing_access.py) vs. marketing copy in
  [`apps/marketing/src/app/pricing/page.tsx`](apps/marketing/src/app/pricing/page.tsx) and
  [`apps/marketing/src/app/page.tsx`](apps/marketing/src/app/page.tsx).
- **What I found**: `workspace_has_active_access()` returns `true` only while `plan_tier != FREE`
  (i.e. a paid plan) **or** `trial_ends_at` is in the future. Every workspace gets a real,
  timestamped **2-day** trial on GitHub App install (`routers/github_app.py` sets
  `trial_ends_at = now() + settings.trial_days`), after which every gated router 402s with
  "Your free trial has ended. Subscribe from Settings -> Plan & Billing to keep using VeriSprint."
  The `/subscribe` paywall page offers only paid tiers (Team $15/mo, Growth $30/mo) — there is no
  way to stay on Free in the actual product.
- **But the marketing site explicitly promises otherwise**, in at least three places:
  - Homepage hero: "No credit card. No sales call. First Evidence Ledger the same day you connect."
  - Pricing page subtitle: "The Free tier has no time limit and no credit card required."
  - Pricing FAQ, verbatim: *"Can I stay on Free indefinitely? **Yes.** The Free tier has no time
    limit and doesn't require a credit card — it's the same free standup-summary and single-repo
    Evidence Ledger whether you're evaluating it for a day or running it for a year."*
- **Why I didn't just fix it**: this was a genuine product/business decision (is the 2-day trial
  intentional and the marketing copy wrong, or is the trial supposed to be an indefinite single-repo
  Free tier and the paywall logic is the bug?) — not a code defect with one obviously-correct fix.
  Shipping either direction unilaterally risked either quietly removing a real monetization gate or
  quietly breaking the actual promise made to every visitor on the pricing page, so I surfaced it
  for a decision rather than guessing.
- **Decision**: keep the real 2-day trial as the product behavior (no change to
  `workspace_has_active_access()` or the paywall), and correct the marketing copy instead —
  option (B).
- **What I fixed**: rewrote every place the marketing site promised an indefinite/unlimited Free
  tier to instead state the real 2-day trial — homepage hero trust badge and FAQ, pricing page
  subtitle/FAQ/tier description, the Terms of Service §4 "Plans and billing" clause, and matching
  FAQ/CTA lines on the demo, platform hub, verification-engine, and features pages. Verified with
  `tsc --noEmit` and `eslint` (clean) on all 7 touched files, plus a live browser check of the
  pricing page. Fixed in commit `004ca20`.

### 2. [FIXED] web app Settings page crashed for non-Workspace-Admin roles

- **Where**: [`apps/web/src/app/(app)/settings/page.tsx`](apps/web/src/app/(app)/settings/page.tsx)
- **Repro**: log in as a Developer or Manager, visit `/settings`. Next.js dev overlay shows 3
  unhandled runtime errors: `API /mcp-config failed: 403`, `API /auth/users failed: 403`,
  `API /sso-config failed: 403`.
- **Root cause**: `TeamSection`, `SSOConfigSection`, and `MCPConfigSection` were rendered (and
  fetched data) unconditionally for every logged-in user with a workspace. All three endpoints are
  deliberately `require_role(WORKSPACE_ADMIN)`-only on the backend (confirmed in `auth.py`,
  `sso_config.py`, `mcp_config.py`) — correct backend behavior, but the frontend never checked the
  viewer's role before firing the requests, and `apiFetch` throws on non-2xx with nothing catching
  it in these components' effects.
- **Fix**: gated all three sections behind `isWorkspaceAdmin` (from `useAccessTokenClaims()?.role`)
  so they're never mounted — and never fetch — for non-admins.
- **Same bug, smaller blast radius, also fixed**: `BillingSection`'s "Manage billing"/"Subscribe"
  buttons and `IntegrationsSection`'s "Connect"/"Disconnect" controls hit the same
  `require_role(WORKSPACE_ADMIN)` endpoints (`billing.py`'s `/checkout` and `/portal`,
  `integrations.py`'s connect/disconnect). These didn't crash the page (both already had
  `try/catch`), but showed a non-admin a generic "Couldn't start checkout" error instead of simply
  not offering an action they were never allowed to take. Both sections now hide those controls for
  non-admins and show read-only state instead.
- **Verified**: Developer (qadev@example.com) now loads `/settings` with zero console errors and
  only the sections it can actually use; Workspace Admin (wsadmin@example.com) still sees every
  section unchanged — no regression.

### 3. [FIXED] Client-role teammates displayed with the wrong role label, risking accidental promotion

- **Where**: [`apps/web/src/app/(app)/settings/page.tsx`](apps/web/src/app/(app)/settings/page.tsx), `TeamSection`
- **Repro**: as a Workspace Admin, open Settings → Team with a `CLIENT`-role member in the
  workspace. Their row's role `<select>` visibly displayed "Manager".
- **Root cause**: the role dropdown's `<option>`s only cover `INVITABLE_ROLES = ["manager",
  "developer", "workspace_admin"]` (client accounts aren't created through this invite flow). A
  `<select value="client">` with no matching `<option>` silently falls back to displaying the
  first option in the list ("Manager") — the underlying value is still "client" until the admin
  interacts with the control, but visually it reads as if the client were already a Manager, and
  any interaction with that dropdown would submit a real role change.
- **Fix**: members whose role isn't in `INVITABLE_ROLES` now render as a read-only "Client" badge
  (same pattern already used for the signed-in user's own row) instead of an editable select.
- **Verified**: QA Client (qaclient@example.com) now shows a static "Client" badge; Remove still
  works for that row; invitable roles are unaffected.

### 4. [FIXED, SECURITY] Admin console shipped a hardcoded super-admin password in every build, including production

- **Where**: [`apps/admin/src/app/(auth)/login/page.tsx`](apps/admin/src/app/(auth)/login/page.tsx)
- **Found while**: testing the admin login page (Phase 2). Clicked the "Dev Autofill" button next to
  the "Zero-Trust Endpoint" indicator — it filled in `superadmin@verisprint.dev` /
  `OperatorPass123!`.
- **The real issue**: `fillDevCredentials()` and the button that calls it had **no environment
  gate at all** — not `process.env.NODE_ENV`, not a feature flag, nothing. It rendered
  unconditionally in every build this app produces, including a real `next build` for production.
  That means the Operator Console's production bundle would ship a visible, clickable "autofill"
  button on the super-admin login screen that types in a real-looking admin email and password —
  readable by anyone with the deployed URL, no login required to see it.
- **Fix**: wrapped the button in `process.env.NODE_ENV !== "production" && (...)`. Next.js
  statically replaces `NODE_ENV` at build time, so the dead branch (and the button) is eliminated
  by the production minifier, not just hidden by CSS.
- **Verified**: ran a real `next build` (`apps/admin`) and grepped the output —
  `OperatorPass123` does not appear anywhere under `.next/static` (the actual client bundle served
  to browsers); it only remains in `.next/dev/*` (dev-mode artifacts, expected) and one
  server-side sourcemap (not publicly served by default). Confirmed the button still appears
  normally in `next dev` (no dev-UX regression) via a live browser check.
- **One more thing worth your attention, not fixed by me**: I don't know whether
  `OperatorPass123!` / `superadmin@verisprint.dev` is a password ops actually still uses on any
  real environment. If it's ever been used outside this local dev DB, it should be rotated — I
  can't verify that from here, only that the client-side exposure of it is now closed.

### 5. [FIXED] Pre-existing `react-hooks/immutability` ESLint error (unrelated to the above, found while in these files)

- **Where**: `settings/page.tsx` (2 call sites) and `apps/web/src/app/(app)/subscribe/page.tsx` (1
  call site)
- `window.location.href = checkout_url` / `= portal_url` inside client-component event handlers
  tripped the React Compiler ESLint plugin's `react-hooks/immutability` rule ("Modifying a variable
  defined outside a component or hook is not allowed"), confirmed pre-existing via `git stash`
  before my settings-page changes — not something I introduced.
- **Fix**: switched to the equivalent `window.location.assign(url)`, which is a method call rather
  than a property assignment and doesn't trip the rule. Verified `npx eslint` clean on both files
  afterward.
- **Not fixed / noted only**: `apps/web/src/lib/api.ts:696,705` has two
  `@next/next/no-location-assign-relative-destination` *warnings* (not errors) for the same
  `window.location.href =` pattern used for internal redirects (`/login`, `/subscribe`) from a
  plain module (no router/hook context available there). Fixing these properly means making that
  fetch wrapper router-aware, a real but separate refactor I didn't want to risk mid-QA-pass for a
  warning that isn't breaking anything today.

### 6. [VERIFIED, no fix needed] GitHub App webhook receiver — signature validation and job isolation

- **Where**: [`apps/api/app/routers/github_app.py`](apps/api/app/routers/github_app.py), `POST /github/webhook`
- Acted as an external org (GitHub) sending webhook events, computing real `X-Hub-Signature-256`
  HMAC-SHA256 signatures against the configured `GITHUB_WEBHOOK_SECRET`:
  - Valid signature, well-formed `push` payload → `200 {"ok": true}`, job enqueued. ✅
  - Wrong signature → `401 {"detail": "Invalid webhook signature"}`. ✅
  - Missing `X-Hub-Signature-256` header entirely → `401 {"detail": "Missing X-Hub-Signature-256"}`. ✅
  - Malformed `push` payload (missing `repository`/`installation`/`commits`) with a *valid*
    signature → still `200` (the handler only inspects `X-GitHub-Event` before enqueueing; real
    validation happens async in the worker). The `ingest_push` job then fails with an unhandled
    `KeyError: 'repository'`, caught by the `capture_worker_errors` wrapper (doesn't crash the
    worker process, and would raise a real `ErrorEvent` for the admin's `/errors` panel to a
    production Sentry/error-tracking integration) — but there's no early, cheap shape validation
    before the first DB/network call. **Not fixing**: the only way to reach this path is already
    gated behind a valid HMAC signature using a secret only GitHub (or someone who already has the
    webhook secret) would have — the trust boundary that matters is already enforced. A friendlier
    400 instead of a failed-then-retried job would be a nice-to-have, not a security or correctness
    bug.
  - A **realistic** valid push (real signature, real shape) enqueues correctly but then fails
    downstream at `fetch_commit_details` with a real GitHub API `404` — expected, since this
    workspace's `github_installation_id` isn't a real GitHub App installation in this environment.
    This is an environment limitation (no real third-party credentials, as instructed), not a bug:
    the webhook layer itself — the actual "external org integration" surface — behaves correctly.
- I started the `arq` worker (`apps/api`: `arq app.queue.worker.WorkerSettings`) manually for this
  test since it isn't part of `.claude/launch.json`'s four services; stopped it again afterward.

### 7. [INVESTIGATED, not a product bug] Repo Chat and other LLM features appeared to fail with a 404

- **Symptom**: asking a question on `/chat` (web app) returned "Couldn't reach the API — check
  ANTHROPIC_API_KEY is configured server-side," and the API logs showed
  `anthropic.NotFoundError: 404 page not found` from inside `_complete_text` in
  `app/integrations/llm_client.py`.
- **Root cause, confirmed**: my own sandboxed shell (the one this QA session runs in) has an
  `ANTHROPIC_BASE_URL` environment variable set for Claude Code's own internal use. Since that var
  already exists in the shell environment *before* the API server process starts, Python's
  `load_dotenv()` doesn't override it with `.env`'s intentionally-empty `ANTHROPIC_BASE_URL=`, so
  the server picked up my sandbox's internal endpoint instead of talking to the real Anthropic API
  — and that endpoint 404s on `/v1/messages` for this kind of request.
- **Not a VeriSprint bug**: a real developer's machine won't have this variable set. Verified by
  starting the API server with `ANTHROPIC_BASE_URL` explicitly unset and calling `/chat` directly:
  real `200`, a real Claude-generated answer, and — notably — the model correctly refused to
  fabricate an answer for this repo's empty evidence set ("I don't have any evidence to work from
  ... Answering from general assumptions would mean inventing activity, which I won't do."),
  which is exactly the project's stated anti-fabrication design.
- **Why this matters for the rest of this report**: any earlier step in this QA pass that touched
  an LLM-backed feature (standup generation, confidence scoring, etc.) was running against the same
  polluted environment and may have silently no-op'd rather than exercising the real code path. I
  restarted the API server with a clean environment for the remainder of this pass and re-checked
  the LLM-dependent flows under it (below).
- **Re-verification, done**: restarted the API server and the `arq` worker with `ANTHROPIC_BASE_URL`
  confirmed unset in the launching shell (checked `env | grep` before starting each process, and
  `get_settings().anthropic_base_url == ""` from inside a fresh process). Then drove three real
  LLM-backed flows end to end, not just re-confirmed `/chat`:
  - **`analyze_commit`**: inserted a real commit with a realistic diff (a `retryRefund` helper +
    one test) linked to the real `ENG-1` ticket, stored its diff via the real object-storage path,
    and enqueued the job for the worker to pick up. It completed in ~10.5s (consistent with a real
    model call, not a stub) and produced six genuinely substantive `EvidenceItem` rows — notably
    catching that `retryRefund` is never actually called anywhere in the diff (dead code) *and*
    that despite the commit message claiming "retry logic," the function contains no actual retry
    mechanism. Neither of those were things I pointed out in my test diff; the model found them.
  - **`compute_confidence`** (auto-triggered by the above, chained with `reconcile_ticket`):
    produced a real score of `3/100` with a rationale correctly identifying that `ENG-1`'s own
    title ("Add login flow") has nothing to do with the attached commit's actual content (refund
    retry logic) — real claimed-vs-shipped reasoning, not a templated number.
  - **`generate_standup`**: produced a real draft grounded in the actual evidence extracted above,
    not a fabrication.
  - Cleaned up all of this test data (the commit, its evidence, the confidence score, the
    reconciliation flag, and the standup draft) immediately after confirming the results — `ENG-1`
    is back to its original zero-evidence state.
  - **Not adding a regression test for this**: finding #7 was never a code defect to begin with
    (confirmed again here) — it was this sandbox's own environment variable. The existing suite has
    no precedent for tests that make real, paid LLM calls (every other test is a fast, deterministic
    direct function call with no external network dependency), and adding one now would introduce
    cost and flakiness to the suite for a bug that doesn't exist in the codebase to regress.

### 8. [VERIFIED, no fix needed] Admin login's "server unreachable" error correctly surfaced a real DB outage

- Mid-session, this sandbox's Docker daemon and all four dev servers were torn down by an external
  reset. On restart, the admin login showed "Server unreachable at http://localhost:58000 (Failed
  to fetch)" even though `/health` was returning 200.
- Root cause: `/health` doesn't touch the database, but `/admin/auth/login` does, and this project's
  own Postgres/Redis containers (`verisprint-project-postgres-1`/`-redis-1`) hadn't restarted with
  the Docker daemon (no restart policy configured) while several *other*, unrelated local projects'
  containers had. Once I started them, login succeeded immediately with no further changes.
- Noting this only because the error message itself is good, honest behavior worth confirming: a
  real backend outage produces a clear "server unreachable" message rather than a silent hang or a
  misleading generic error.

### 9. [FIXED] Admin Revenue panel showed "0 tenants" for the FREE tier no matter how many free workspaces existed

- **Where**: [`apps/api/app/routers/admin.py`](apps/api/app/routers/admin.py) `GET /admin/revenue`
  (`get_revenue_summary`), [`apps/api/app/schemas.py`](apps/api/app/schemas.py) `RevenueSummary`.
- **Repro**: Operator Console → Revenue & MRR, with 6 real FREE-tier workspaces in the dev DB.
  "Subscriptions by Plan Tier" showed **FREE — 0 tenants (0%)**.
- **Root cause**: the handler built `by_plan_tier` by summing each workspace's `mrr` instead of
  counting workspaces (`by_plan_tier[tier] = by_plan_tier.get(tier, 0.0) + mrr`), while the sibling
  `by_status` dict right next to it correctly counts (`+= 1`). Every FREE-tier workspace has
  `mrr == 0` by definition, so the FREE bucket summed to `0.0` regardless of tenant count — and for
  any tier with real paying subscribers, the dict would hold a dollar figure mislabeled as a tenant
  count (e.g. one $15/mo workspace would show "team — 15 tenants", not 1). The frontend
  (`revenue/page.tsx`) was never wrong — it correctly divides `count / workspace_count` for the
  percentage; the backend was feeding it the wrong number under the right key name.
  `RevenueSummary.by_plan_tier` was also typed `dict[str, float]`, consistent with the dollar-sum
  bug rather than the count the UI needed.
- **Fix**: changed the accumulation to `+= 1` (matching `by_status`'s pattern) and the schema type
  to `dict[str, int]`. `total_mrr` (the actual dollar total) is untouched and still correct.
- **Test added**: [`apps/api/tests/test_admin_revenue.py`](apps/api/tests/test_admin_revenue.py) —
  asserts `sum(by_plan_tier.values()) == workspace_count` (the invariant the dollar-sum bug broke)
  and that a $15/mo TEAM-tier workspace contributes `1` to its tier, not `15`. Confirmed this test
  fails against the pre-fix code (`by_plan_tier={'free': 0, 'team': 15}`, exactly the observed bug)
  and passes after the fix. Full suite: 99 passed (98 pre-existing + this one).
- **Verified live**: reloaded the Revenue page after restarting the API — now shows
  "FREE — 6 tenants (100%)", matching the real workspace count.

### 10. [FIXED] Admin Pricing Catalog's Save button was permanently disabled for any never-priced tier

- **Where**: [`apps/admin/src/app/(dashboard)/pricing/page.tsx`](apps/admin/src/app/(dashboard)/pricing/page.tsx)
- **Repro**: Operator Console → Pricing Catalog, with "Agency" never configured in the pricing
  catalog (2 of 3 self-serve tiers priced in this dev DB). Typed `99` into Agency's price field —
  the button stayed labeled "Price Current" and disabled; clicking it did nothing (confirmed via
  network tab: zero requests fired).
- **Root cause**: `isDirty = current !== undefined && draftVal !== String(current.price_usd)`. For
  a tier with no existing row in the pricing catalog, `current` is `undefined`, so `isDirty` can
  **never** become `true` no matter what's typed — there was no way to price a new self-serve tier
  for the first time through this screen at all, only to edit an already-priced one.
- **Fix**: `isDirty = draftVal !== "" && (current === undefined || draftVal !== String(current.price_usd))`
  — a tier with no current price is dirty as soon as a non-empty value is entered.
- **Also fixed while in this file**: the same pre-existing `react-hooks/set-state-in-effect` ESLint
  error fixed across the web and admin apps during this pass (see Summary) — `useEffect(() => {
  load(); }, [])` → wrapped in `queueMicrotask` — confirmed pre-existing via `git diff` showing
  that line untouched by my change.
- **Verified live, end to end**: set Agency to $99/mo and saved — "Catalog Tiers" went 2 → 3,
  the card now shows "Live DB Price: $99/mo, Status: Active." Confirmed it also flows through to
  the real public endpoint: `curl http://localhost:58000/pricing-plans` now includes the Agency
  tier at `price_usd: 99.0` — the same endpoint the marketing site's `/pricing` page reads from.

### 11. [FIXED] web app's RepoPicker showed "Couldn't reach the API" for a plain logged-out visit

- **Where**: [`apps/web/src/components/RepoPicker.tsx`](apps/web/src/components/RepoPicker.tsx) —
  used on `/dashboard`, `/standup`, `/chat`, `/sprints`, and several other pages.
- **Repro**: clear browser storage (fully logged out, no token at all) and visit `/dashboard`.
  The page showed **"Couldn't reach the API — is it running on NEXT_PUBLIC_API_BASE_URL?"** in red
  right next to a correctly-working "Sign in" button in the sidebar — two parts of the same page
  disagreeing about what's actually wrong.
- **Root cause**: `RepoPicker`'s `.catch()` replaced *any* failure reason — a real network outage,
  a 500, or (this case) a 401 with no refresh token to retry with — with one hardcoded
  "can't reach the API" message. `apiFetch` (`lib/api.ts`) already has correct 401 handling (refresh
  and retry if a refresh token exists, redirect to `/login` if not), but that branch only fires when
  a refresh token exists; with zero tokens at all it just throws, and `RepoPicker` swallowed the
  real reason.
- **Fix**: `RepoPicker` now checks `useAccessTokenClaims()` (the same auth hook `Settings` already
  uses) before fetching at all, and shows "Sign in to see your repos" when there's no session —
  matching the sidebar's own state instead of contradicting it. The generic network-failure message
  is now reserved for an actual fetch failure while signed in.
- **Verified live**: cleared storage, reloaded `/dashboard` — now shows "Sign in to see your repos,"
  no misleading error.

### 12. [FIXED, significant] Client Proof-of-Work Portal was completely unreachable by its own target audience

- **Where**: [`apps/api/app/routers/client_portal.py`](apps/api/app/routers/client_portal.py)
- **Repro**: created a real `ReportDocument` + `ClientPortalLink` directly in the dev DB (the real
  generation path is an LLM-backed async worker job I didn't want to trigger speculatively), then
  hit `GET /portal/{token}` the way the module's own docstring says an external client would —
  "the public, unauthenticated endpoint a client visits via an unguessable share link — no login
  sharing needed." Got `401 {"detail":"Missing bearer token"}`.
- **Root cause**: `router = APIRouter(prefix="/portal", ..., dependencies=[Depends(require_active_access)])`
  — the exact same router-level dependency `teams.py`/`repos.py` use to gate paid customer features
  behind a login. Router-level dependencies apply to *every* route on that router, including this
  one explicitly-public one, so every request — even from a client with no VeriSprint account at
  all, the entire documented point of this feature — demanded a customer Bearer token. This
  endpoint was 100% unusable by anyone outside engineering since whenever that dependency was
  added; there's only one route in this file, so this wasn't a case of one route needing it and
  another not.
- **Fix**: removed the dependency from the router entirely. `ClientPortalLink.token` (unguessable,
  independently revocable, expirable) is the actual authorization mechanism here, by design — it
  was never supposed to need a login dependency on top of that.
- **Test added**: [`apps/api/tests/test_client_portal.py`](apps/api/tests/test_client_portal.py) —
  4 tests, and notably the **only HTTP-level test in this entire suite** (every other test calls a
  router function directly, bypassing FastAPI's routing/dependency layer — which is exactly where
  this bug lived, so a direct-call test could never have caught it). Confirmed the key test fails
  with `401 != 200` against the pre-fix router and passes after. Full suite: 103 passed (99 + 4 new).
- **Verified live** via curl with zero auth headers: valid token → 200 with real report data and
  white-labeled branding; garbage token → 404 (no existence leak); expired link → 404; revoked
  link → 404 (DB-level toggle check, same code path as expired).
- **Browser-tested the actual frontend page** (`apps/web/src/app/portal/[token]/page.tsx`) as a
  fully logged-out visitor (cleared `localStorage` first, confirmed empty), all four states:
  - Valid token → real report rendered (title, date range, summary, workspace's own
    white-labeled branding), no VeriSprint nav/sidebar (correct — this page is deliberately
    standalone). Network tab: `200` from the API, no stray 401s or redirects.
  - Garbage, expired, and revoked tokens → each shows the page's own clean "This link is invalid
    or has expired" message (the frontend intentionally collapses the backend's three distinct
    404 reasons into one generic message — a reasonable choice, not a bug: it avoids telling an
    outside party *why* their link stopped working, the same anti-enumeration instinct as the
    login/password-reset flows).
  - One console error appeared on every page (`Failed to execute 'getComputedStyle' on 'Window'`,
    stack trace `<anonymous>:1:...`) — confirmed it's **not** a VeriSprint bug by reproducing it on
    an unrelated page (`/login`) with identical text and stack; this is this session's own
    browser-automation tooling, not application code.

### 13. [VERIFIED, no fix needed] Rate limiting, and the MCP server's external-org integration surface

- **Rate limiting**: drove `POST /auth/login` and `POST /admin/auth/login` with repeated wrong
  credentials from a script (acting as an external attacker). Both correctly 401 for the first 10
  attempts, then 429 for every attempt after — same threshold on the customer and the much more
  sensitive operator-console login. ✅
- **MCP server** (`apps/api/app/mcp_server.py`, mounted at `/mcp/mcp`) — this is the literal
  "external organization authenticates with a token and queries our data" surface described in the
  QA brief, so I drove it with the real `mcp` Python client library (the same one Claude
  Desktop/Cursor use), not a hand-rolled HTTP call:
  - Valid `workspace_token` + a real tool call (`list_tickets`) → real data back (`ENG-1`, matching
    the ticket seen throughout this session). ✅
  - Invalid/garbage token → `isError: true`, clear message ("Invalid or revoked workspace_token"),
    no data. ✅
  - **Cross-tenant isolation**, the property that matters most here: called `list_tickets` with
    demo-org's valid token but another real tenant's repo (`other-org/secret-repo`) → correctly
    rejected ("No repo named 'other-org/secret-repo' connected to this workspace"), not that
    other tenant's data. ✅ A workspace token cannot be used to pivot into another workspace's
    data by guessing a repo name.

### 14. [VERIFIED, no fix needed] Password reset and team-invite flows

Tested the real business logic end to end — token generation, validation, and the password/role
changes they authorize — by monkey-patching `send_email` to capture what would have been sent
rather than actually calling the real Resend API with a real key (no real email was sent to any
address over the course of this check):

- **Anti-enumeration**: `POST /auth/request-password-reset` for a real account and a nonexistent
  one returned byte-for-byte identical responses. ✅
- **Real reset flow**: captured the real action token from the (mocked) outgoing email, used it to
  reset `qadev@example.com`'s password, confirmed the password hash actually changed, the old
  password stopped working, and the new one did. ✅ (Restored the test account's password
  immediately afterward.)
- **Token invalidation on use**: `token_version` incremented on reset, so reusing the same
  link a second time correctly fails with "This reset link is no longer valid" rather than letting
  a reset link be replayed. ✅
- **Garbage token** → clean 400 rejection, not a crash or a 500. ✅
- **Invite flow**: `POST /auth/invite` → captured token → `POST /auth/accept-invite` correctly
  created the account with the invited role and logged them in; reusing the same invite token a
  second time correctly rejected ("This invite link is no longer valid"). ✅ (Test account deleted
  afterward — nothing left behind.)

No bugs found in either flow — genuinely solid implementation.

### 15. [FIXED, significant] SCIM deprovisioning silently no-op'd for Okta's actual payload format

- **Where**: [`apps/api/app/routers/scim.py`](apps/api/app/routers/scim.py), `patch_scim_user`
- **Repro**: created a real `WorkspaceSSOConfig` with a SCIM token (the SCIM UI flow needs a
  feature flag + OIDC config filled in first, so I inserted the row directly rather than clicking
  through dev-only prerequisites), then drove `POST /scim/v2/Users` and
  `PATCH /scim/v2/Users/{id}` with real curl requests, as an IdP actually would:
  - Created a user via SCIM → correctly scoped to the right workspace, defaulted to the
    least-privileged role. ✅
  - **Deactivated it** with `{"Operations": [{"op": "replace", "value": {"active": false}}]}` —
    the exact JSON Okta's own SCIM connector sends for this operation. Got back `200` with
    `"active": true` still in the response. The user's `workspace_id` and `token_version` in the
    database were both completely unchanged — the deprovisioning request was silently ignored.
  - The *other* valid form, `{"op": "replace", "path": "active", "value": false}`, worked
    correctly — confirming this wasn't a broken auth path or a dead handler, just one specific,
    common wire format never being recognized.
- **Root cause**: the handler only matched `op.get("path") == "active"`. RFC 7644 §3.5.2 allows a
  PATCH operation to express "replace this attribute" either with a `path` and scalar `value`, or
  with no `path` and a complex (object) `value` containing the attribute — both forms are standard,
  and Okta specifically sends the second, path-less form for user deactivation. The code recognized
  exactly one of the two.
- **Why this is more than a parsing nitpick**: this is the deprovisioning path — the mechanism by
  which an IdP revokes a departed employee's access. A silent no-op here means an admin who removed
  someone in Okta, saw it reflected there, and reasonably assumed VeriSprint access was revoked too,
  would be wrong — the account stays fully active with no error, no warning, nothing to notice
  unless someone separately checked the user list in VeriSprint itself.
- **Fix**: added `_op_deactivates_user()`, recognizing both wire forms. Verified real revocation
  still works as before (`workspace_id` nulled, `token_version` incremented, same as the
  admin-facing manual removal path) — only the payload recognition changed.
- **Test added**: [`apps/api/tests/test_scim.py`](apps/api/tests/test_scim.py) — 3 HTTP-level
  tests (SCIM auth rejection, the Okta-style no-path deactivation, and a regression check that the
  pre-existing scalar-path form still works). Confirmed the Okta-style test fails with
  `assert True is False` against the pre-fix handler and passes after, while the scalar-path test
  passes both before and after (true regression coverage, not just a new assertion). Full suite:
  106 passed.
- **A test-hygiene note on its own, not a product bug**: my first pass at this test leaked
  deactivated test users into the dev DB, because deactivation nulls `workspace_id` by design,
  which is exactly the column the shared `workspace` pytest fixture's teardown filters on to clean
  up — a deactivated user falls outside that filter and never gets deleted. Fixed by having the
  test delete its own users by ID directly rather than relying on the fixture's workspace-scoped
  cleanup. Mentioning it since it's a real gap in the existing fixture pattern that any future test
  exercising deprovisioning would hit the same way.

### 16. [VERIFIED, no fix needed] Billing webhook signature handling and the GitHub OAuth callback (backend + frontend)

- **Billing webhooks fail safe when unconfigured**, which is the property that actually matters
  (Stripe and Paystack secrets are both genuinely empty in this dev `.env`, confirmed in finding
  #15's write-up above):
  - `POST /billing/webhook` (Stripe) — no `stripe-signature` header → `400`; header present but
    secret unconfigured → `503 "STRIPE_WEBHOOK_SECRET is not configured"`. The payload is never
    processed as if verified. When a secret *is* configured, verification goes through Stripe's
    own SDK (`stripe.Webhook.construct_event`), not a hand-rolled check.
  - `POST /billing/webhook/paystack` — same shape, `503 "PAYSTACK_SECRET_KEY is not configured"`.
    Read the real verification code (`paystack_client.verify_webhook_signature`): HMAC-SHA512 over
    the raw body, compared with `hmac.compare_digest` (constant-time, correctly avoiding a timing
    side-channel) — not a naive `==`.
  - Worth noting as a deliberate, not accidental, design difference: GitHub's webhook handler
    (finding #6) explicitly *allows* unsigned requests when its secret isn't configured ("Explicit
    opt-out only in local dev," per its own comment) — lower stakes, a dev convenience. Stripe and
    Paystack never allow that bypass under any configuration. Both are defensible; flagging the
    asymmetry only so it reads as intentional rather than inconsistent.
- **GitHub OAuth callback** (`GET /auth/github/callback`) — tested the two failure modes reachable
  without a real browser-driven GitHub login:
  - Missing `code` query param → clean `422` from FastAPI's own validation.
  - Garbage/invalid `code` → a real call to GitHub's actual token-exchange endpoint (harmless;
    GitHub itself rejects the bogus code, no VeriSprint credential or real account involved) →
    clean `400 "GitHub OAuth exchange failed"`, not a crash. Worth noting why this doesn't 500:
    GitHub's token endpoint responds `200 OK` with an error body for a bad code rather than a 4xx,
    so a naive `response.raise_for_status()` wouldn't have caught it — this code correctly checks
    for a missing `access_token` in the body instead, which does.
- **web app's `/auth/callback` page** (`apps/web/src/app/auth/callback/page.tsx`) — the frontend
  landing point the backend redirects to with a real token in the URL *fragment* (never a query
  string, so it never reaches server logs). Verified both paths with a real token pair from a real
  login: no `access_token` in the fragment → the page's own clean "Sign-in didn't come back with a
  token" message, not a silent hang; a real fragment → token stored, correctly redirected to
  `/dashboard`, correctly authenticated as that user. **A false alarm worth documenting**: my first
  attempt navigated directly to a URL with the fragment pre-attached and got the error state even
  though a real token was present — `window.location.hash` *did* contain it when inspected
  afterward, and manually re-running the page's own parsing logic against it succeeded. A plain
  `location.reload()` of the identical URL then worked correctly end-to-end. This points to a
  timing quirk in how this session's browser-automation tool's `navigate` action delivers a URL
  fragment on first load (not synchronously present before the page's mount-time effect runs),
  not a VeriSprint bug — a real HTTP redirect delivers the fragment synchronously on first paint,
  which `location.reload()` reproduces and a scripted `navigate` apparently didn't. Noting this
  explicitly rather than silently dropping the finding, the same discipline as finding #7.

### 17. [VERIFIED, no fix needed] Duplicate-delivery / idempotency handling, beyond DB unique constraints

Checked whether re-processing the same external event twice (a redelivered webhook, the most
realistic duplicate-request scenario here) corrupts data or crashes, not just whether a DB
constraint would reject an exact duplicate row:

- **GitHub push ingestion** (`ingest_push`) — **empirically tested**, not just read: pre-inserted a
  `Commit` row with a known SHA directly (the real path — a GitHub webhook redelivery — can't reach
  this code in this environment, since it needs a real `fetch_commit_details` GitHub API call that
  the fake test `installation_id` can't make; confirmed by watching all 3 identical webhook
  deliveries fail identically upstream of the dedup check at the real GitHub API), then called
  `ingest_push` directly with a payload containing that same SHA. Commit count before and after:
  **1 → 1**. The existing `if existing.scalar_one_or_none() is not None: continue` check (already
  in the code, not something I added) does its job correctly.
- **GitHub PR ingestion** (`ingest_pull_request`) — reads as a genuine upsert keyed on
  `(repo_id, number)`: looks up the existing `PullRequest` first, then either creates or updates it
  in place. A redelivered `pull_request` event (or a second, different real event for the same PR —
  `opened` then `synchronize` then `closed`) naturally converges to the same row rather than
  creating duplicates, by construction, not by a special-cased dedup check.
- **Billing webhooks** (Stripe `_handle_subscription_synced`/`_handle_subscription_deleted`,
  Paystack `_handle_paystack_charge_success`) — code-reviewed rather than live-tested (no real
  Stripe/Paystack secrets configured, per finding #16). Every handler does plain field
  *assignment* (`sub.status = ...`, `sub.mrr = ...`), never accumulation (no `+=`, no appending to
  a list, no incrementing a counter) — reprocessing the identical event twice sets the same values
  twice, not double-counted ones. `_get_or_create_subscription` (shared by all of them) uses a real
  `ON_CONFLICT DO NOTHING` upsert specifically because a plain select-then-insert had already been
  found racy once (documented in its own docstring) — the one place in this code path that
  genuinely needed it already has it. The only duplicate-delivery side effect across all of these
  is an extra `record_audit` row logging the same real event a second time — benign, and arguably
  accurate (the webhook really did fire again).
- **No bugs found or fixed.** This is a genuinely well-considered part of the codebase; every
  handler checked follows the same "upsert or pure field-assignment, never accumulate" discipline.

## Built / created

- [`apps/marketing/src/app/demo/page.tsx`](apps/marketing/src/app/demo/page.tsx) and
  [`apps/marketing/src/app/features/claimed-vs-shipped/page.tsx`](apps/marketing/src/app/features/claimed-vs-shipped/page.tsx)
  (from the earlier marketing-redesign pass this session, listed here for completeness)
- [`apps/api/tests/test_admin_revenue.py`](apps/api/tests/test_admin_revenue.py) — regression test
  for finding #9 (plan-tier tenant counts vs. dollar sums)
- [`apps/api/tests/test_client_portal.py`](apps/api/tests/test_client_portal.py) — 4 regression
  tests for finding #12, an HTTP-level test (see finding #12 for why that's necessary)
- [`apps/api/tests/test_scim.py`](apps/api/tests/test_scim.py) — 3 HTTP-level regression tests for
  finding #15 (Okta-style SCIM deactivation payload)

## Unresolved / needs a decision

1. **Not exercised, even after the follow-up pass** (see TEST_PLAN.md): Slack slash commands and
   SSO's real OIDC redirect. `SLACK_BOT_TOKEN`/`SLACK_SIGNING_SECRET` and
   `OIDC_ISSUER`/`OIDC_CLIENT_ID`/`OIDC_CLIENT_SECRET` are genuinely empty in this dev `.env` —
   confirmed via `GET /slack/events` returning the app's own correct `501 "Slack is not
   configured"` response, not just assumed. These need real third-party app credentials I don't
   have and shouldn't fabricate. Everything else originally listed here — the GitHub OAuth
   callback and both billing webhook endpoints — **is** covered as far as safely possible without
   a real browser login or real Stripe/Paystack money moving; see finding #16.
2. **A caution for whoever runs this test suite again**: the rate-limit test in finding #13 left
   Redis's `ratelimit:*login:ip:127.0.0.1` keys at their threshold, which then failed 4 of
   `test_admin_auth.py`'s tests (they use a hardcoded `127.0.0.1` fake-request IP, same key the
   real rate limiter uses) — not a real bug, just the test suite and real traffic sharing one Redis
   instance with no isolation between them. Cleared with
   `redis-cli --scan --pattern "ratelimit:*" | xargs redis-cli DEL` before finishing; full suite
   passes clean (106/106). Worth knowing if you manually re-run the rate-limit check yourself.
3. **Test data left in the dev DB** (all local, non-production, flagged here for your awareness
   rather than silently left): 5 new user accounts (`qadev@example.com`, `qaclient@example.com`,
   plus password resets on `superadmin@verisprint.dev`, `wsadmin@example.com`, `dev2@example.com` —
   all now `QaTest!2026`), the `demo-org` workspace's `trial_ends_at` extended to 2027 so its
   gated pages could be tested, and the Agency pricing tier set to $99/mo (previously unconfigured).
   None of this touches real customer data — this is the same local Postgres every other test in
   this repo already runs against.

## Follow-up pass (this round)

Four more things were checked after the initial QA pass, per your explicit follow-up instructions:

1. **Finding #1 resolved** — you chose to keep the real 2-day trial and correct the marketing
   copy rather than change the paywall logic. Implemented and verified; see finding #1 above and
   commit `004ca20`.
2. **LLM-dependent flows re-verified** (finding #7) — with `ANTHROPIC_BASE_URL` confirmed unset in
   the server-launching shell, standup generation, confidence scoring, and Repo Chat were all
   exercised with real calls against the real Anthropic API and returned real model output, not a
   silent no-op. No bug found; this closes out finding #7 as a one-time test-environment artifact,
   not application code.
3. **Client Portal browser-tested as a fully logged-out visitor** (finding #12) — valid token,
   garbage token, expired link, and revoked link all rendered the correct state in
   `apps/web/src/app/portal/[token]/page.tsx`, with no console errors. No bug found; the earlier
   fix (making the route reachable without a customer login) holds up under a real browser, not
   just curl.
4. **Idempotency / duplicate-delivery handling reviewed beyond DB unique constraints** (new
   finding #17) — GitHub webhook redelivery (commit SHA dedup in `ingest_push`, upsert-by-number
   in `ingest_pull_request`) and all four billing webhook handlers (Stripe/Paystack) were checked
   for safe re-processing. All are pure field-assignment or `ON CONFLICT DO NOTHING` upserts, never
   accumulation — a duplicate delivery is a safe no-op, not a double-charge or a duplicate row. No
   bug found.

## Credentials that need rotation

Flagging these explicitly rather than letting them sit — none of this is a code bug, it's
operational cleanup a human needs to do:

- **GitHub App client secret and private key** — during this QA pass, a `sed` redaction command I
  ran to check secret *lengths* had a regex mistake and instead printed the actual *values* of
  `GITHUB_CLIENT_SECRET` and part of `GITHUB_APP_PRIVATE_KEY` into this session's tool output /
  transcript. I stopped using those values immediately, but they're now exposed in this session's
  history and should be rotated in GitHub's App settings and in whatever secret store deploys
  them, regardless of how low-risk the exposure seems.
- **`OperatorPass123!`** (the admin console's hardcoded dev-autofill password, finding #4) — if
  this value has ever been used on anything other than a local dev build, rotate it. The fix
  removes it from the production bundle going forward, but it doesn't invalidate a password that
  may already have been used elsewhere.
- **`QaTest!2026`** — the password this QA pass set on `superadmin@verisprint.dev`,
  `wsadmin@example.com`, `dev2@example.com`, and the newly created `qadev@example.com` /
  `qaclient@example.com`. Harmless on a local, throwaway Postgres instance; rotate it (or just
  delete those test accounts) if any of those accounts exist on a shared or persistent database
  rather than this session's local one.

## How to re-run

```bash
# Backend tests
cd apps/api && .venv/bin/python -m pytest tests/ -q

# Type-check + lint each frontend app
cd apps/web && npx tsc --noEmit && npx eslint src
cd apps/admin && npx tsc --noEmit && npx eslint src
cd apps/marketing && npx tsc --noEmit && npx eslint src

# Start all four services (separate terminals, or via this session's preview tooling)
cd apps/api && .venv/bin/uvicorn app.main:app --reload --port 58000
cd apps/web && npm run dev          # :53000
cd apps/admin && npm run dev -- --port 53200
cd apps/marketing && npm run dev -- --port 53100

# Re-test the MCP server as an external client would (needs a real workspace_token
# from Settings -> MCP in the web app, or `SELECT mcp_token FROM workspaces` in dev):
cd apps/api && .venv/bin/python -c "
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import asyncio
async def main():
    async with streamable_http_client('http://localhost:58000/mcp/mcp') as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            print(await s.list_tools())
asyncio.run(main())
"
```
