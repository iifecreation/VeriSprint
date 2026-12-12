# Threat model (Phase 0 draft)

Scope: API, worker, dashboard, operator console, marketing site, MCP endpoint, GitHub/Stripe/Paystack/Slack
webhooks, runtime auditor. Method: STRIDE per trust boundary, ranked by likelihood × impact. Status reflects
the code on `claude/verisprint-2` at Phase 0.

## Trust boundaries

1. Internet → API (customer JWT, operator JWT, MCP/agent bearer token, SCIM token, portal share token).
2. GitHub/Stripe/Paystack/Slack → webhook endpoints (shared secret / HMAC).
3. API → worker via Redis/outbox (trusted internal; payloads derived from untrusted repos).
4. Worker → Anthropic (customer code and requirement text leave the platform).
5. Worker → customer staging URLs (runtime auditor; attacker-influenced targets).
6. Repository content, tickets, PR bodies, web pages, model output → engine (all untrusted, prompt-injection sources).
7. Operator console → all tenants' metadata.

## Threats

| # | Threat | Boundary | Current control | Gap / action | Phase |
|---|---|---|---|---|---|
| T01 | Tenant escape / IDOR via guessed IDs | 1 | Per-route workspace checks; UUIDs | Not every table has `workspace_id`; no systematic cross-tenant test per endpoint | 1 |
| T02 | Stolen DB backup yields live credentials | 1 | Refresh tokens hashed | SCIM + MCP tokens plaintext (S1) | 1 |
| T03 | Agent token used to bypass billing or exhaust DB | 1 | Token required | No paywall, no rate limit, unbounded reads (S2) | 1 |
| T04 | Webhook spoofing | 2 | GitHub HMAC `compare_digest`, Stripe `construct_event`, Paystack HMAC, Slack Bolt signing | Delivery-ID dedupe exists (webhook inbox); replay window for Paystack to confirm | 1 |
| T05 | XSS through AI output or repo text | 1 | `RichText` renders React nodes, no raw HTML; CSP static headers | No nonce CSP (PR #5 had one); no XSS payload test | 1 |
| T06 | CSRF on cookie session | 1 | Session cookie + JWT | Confirm SameSite and state-changing routes require bearer | 1 |
| T07 | SSRF through runtime auditor | 5 | Resolve host, block private/loopback/link-local IPs | DNS rebinding between resolve and connect; redirects to private IPs; must pin resolved IP. Allowlist of verified customer domains (ownership proof) missing | 3 |
| T08 | Malicious repository executes code on host | 3 | Engine does not execute repo code today | When builds/tests are added they must run in a disposable sandbox (ADR-0003) | 3 |
| T09 | Prompt injection in repo/claim/PR text changes verdict or triggers actions | 6 | Structured output schema | No test; model output must never create evidence IDs or grant permissions; verdict must be rule-based (ADR-0002) | 3 |
| T10 | Customer code leaked to third parties | 4 | Sentry `data_collection` excludes bodies/AI I/O (PR #7) | Subprocessor disclosure; retention of prompts; no training use statement in terms | 1/6 |
| T11 | Operator abuse | 7 | Separate `AdminAccount`, audit log triggers | No MFA, no time-limited support access, no per-tenant access reason | 1 |
| T12 | Billing abuse (trial farming, quota race, unpaid access) | 1/5/6 | Trial repo cap; usage ledger with idempotency keys (Phase 5); failed payment keeps access only for a grace period, and a late webhook can't revive a canceled subscription (Phase 6, ADR-0006) | Trial repo cap not atomic under concurrency (R08); provider sandbox unverified | 1/6 |
| T13 | Irreversible data deletion by mistake | 1/7 | Typed account-name confirmation | No reauth, no grace period | 1 |
| T14 | Supply chain (npm/pip) | build | `npm audit` + `pip check` in CI | No lockfile for Python; no SAST/secret scan in CI | 1 |
| T15 | False verification result relied on for payment | product | Advisory language | E1: verifier approves claim-only commits. Highest product risk | 1/3 |
| T16 | Public API docs aid reconnaissance | 1 | none | Disable in production (S3) | 1 |
| T17 | Brute force on login/reset | 1 | Rate limiter module exists | Verify per-IP + per-account limits on every auth route | 1 |
| T18 | Stored XSS / CSS injection via workspace branding on the public client portal | 1 | React escapes text; nonce CSP blocks injected script | Logo URL https-only and color `#rrggbb` validated on save and re-checked when the portal is served (R18, `test_rendered_input_safety.py`) | 1 |
| T19 | Configuration and provider internals in customer error messages (setting names, Stripe request IDs, resolved internal IPs) | 1 | Generic 500 handler | `app/public_errors.py`: plain customer text, detail only in the server log; staging-URL errors omit resolved addresses (R19) | 2 |
| T20 | Workspace erasure from a stolen or idle session, or by a support operator impersonating the owner | 1 | Typed workspace name | Owner only; password re-check, or a sign-in within 10 minutes (`auth_time` claim) for GitHub-only accounts; impersonated sessions refused; operator erase needs password and MFA code; every denial audited (R10) | 1 |

## Highest-priority items before any paying customer

T15 (false approvals), T02 (plaintext tokens), T03 (agent bypass), T07 (SSRF hardening before runtime
audits are offered), T11 (operator MFA).
