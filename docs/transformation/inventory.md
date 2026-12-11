# VeriSprint 2.0 transformation inventory

Source of truth is the code. API routes, worker jobs, database tables and settings are listed in
[`inventory-generated.md`](inventory-generated.md), produced by `apps/api/scripts/generate_inventory.py`.
This file covers what that script can't read: applications, pages, integrations, roles and flags.

Dispositions follow `docs/VeriSprint_2/01_PRODUCT_REQUIREMENTS.md` §2: **keep**, **refactor**, **hide**
(server-side flag, data preserved, removed from default nav), **retire** (only after owner approval),
**investigate**.

## Applications

| App | Path | Stack | Port (dev) | Role in 2.0 |
|---|---|---|---|---|
| API | `apps/api` | FastAPI, SQLAlchemy 2.1 async, Alembic, arq worker, Postgres 16 + pgvector, Redis 7 | 8000 | Control plane + engine orchestration |
| Worker | `apps/api/app/queue/worker.py` | arq, 28 jobs + 3 cron | n/a | Execution of ingestion, analysis, sync, reports |
| Dashboard | `apps/web` | Next.js 16, React 19, Tailwind 4, vitest | 53000 | Workspace product |
| Operator console | `apps/admin` | Next.js 16 | 53200 | Platform operator |
| Marketing | `apps/marketing` | Next.js 16 | 53100 | Public site |
| MCP server | mounted at `/mcp` in API | FastMCP | n/a | Agent-native verification (VS-05) |

## Roles (current vs. required)

| Current (`UserRole`) | Required by spec | Gap |
|---|---|---|
| `workspace_admin` | Owner, Admin | No owner/admin split; billing and deletion not owner-only |
| `manager` | Reviewer (partly) | No explicit reviewer permission for milestone decisions |
| `developer` | Engineer | Rename/map |
| `client` | Client | Exists; portal is token-based, not role-based |
| none | Viewer | Missing |
| none | Service account (scoped token) | Only one workspace-wide MCP token, plaintext |
| `AdminAccount` (separate table) | Platform operator | Exists; needs MFA and audited support access |

## Dashboard pages (`apps/web`, 26)

| Route | Disposition | Note |
|---|---|---|
| `/` | keep | Redirect/landing |
| `/login`, `/forgot-password`, `/reset-password`, `/accept-invite`, `/auth/callback` | keep | Add email verification + MFA (Phase 1) |
| `/dashboard` | refactor (**done**, Phase 2) | Delivery risk + verification overview from `GET /dashboard/overview`; productivity signals removed. `GET /dashboard/summary` kept for compatibility, no longer used by the UI |
| `/onboarding` | new (**done**, Phase 2) | VS-01 setup checklist: use case, repo selection within the plan, import confirmation, import progress and retry, then project, requirements or claim, first verification. Linked from the Overview while setup is incomplete |
| `/assurance` | refactor | Core 2.0 surface: projects, requirements, audits, findings (Phase 3) |
| `/chat` | keep (**reworked**, Phase 2) | Repo chat: relevant-only retrieval, abstains instead of guessing, numbered citations with ticket/path/lines/commit or PR, provider errors shown |
| `/reports` | refactor (**done**, Phase 2) | Versioned assurance reports per project: frozen snapshot, JSON/CSV/Markdown/PDF export (server-rendered PDF), print view, scoped expiring revocable shares with a redacted PDF download. Narrative reports (investor update, sprint rollup, onboarding doc, report builder) behind `legacy_reports`, existing documents kept |
| `/audit` | keep | Audit log |
| `/billing`, `/subscribe` | keep | Real provider state only |
| `/settings` | keep | Integrations, MCP token, members |
| `/orphan-commits` | keep | Unclaimed work |
| `/accuracy` | refactor (**done**, Phase 2) | Workspace-level monthly claim calibration (no person in any row, field or filter), same supported rule as the Overview |
| `/dev` | investigate | Per-developer view; must not become a ranking |
| `/team` | refactor | Membership + roles only |
| `/sprints` | investigate | Keep only if tied to verification |
| `/insights`, `/analytics`, `/multi-repo`, `/reviewers`, `/roi` | hide | General analytics; off by default |
| `/standup` | hide | Legacy optional |
| `/portal/[token]` | refactor | Client portal → milestones, decisions, disputes |

## Operator pages (`apps/admin`, 14)

| Route | Disposition | Note |
|---|---|---|
| `/login`, `/forgot-password` | keep | Add MFA |
| `/` overview, `/workspaces`, `/workspaces/[id]`, `/users` | keep | Tenant lifecycle |
| `/revenue`, `/billing`, `/pricing` | keep | Real gateway state; zero price blocked |
| `/flags` | keep | Server-side flags |
| `/audit`, `/errors`, `/metrics` | keep | Ops |
| `/messages` | keep | Contact inbox |
| missing | add | Usage/cost per run, job queue health, incidents, audited support access (VS-09) |

## Marketing pages (`apps/marketing`, 22)

| Route | Disposition | Note |
|---|---|---|
| `/`, `/how-it-works`, `/features`, `/features/claimed-vs-shipped`, `/pricing`, `/demo`, `/docs`, `/security`, `/status`, `/contact`, `/about`, `/changelog` | refactor | Reposition to delivery assurance; remove competitor claims (C1) and unsourced stats |
| `/platform`, `/platform/verification-engine`, `/platform/reporting`, `/platform/risk-automation`, `/platform/enterprise` | refactor | Remove competitor table on `/platform` |
| `/platform/team-health`, `/platform/team-intelligence` | hide (**done**: unlisted, 307 to `/platform`) | Promote legacy analytics; conflict with "not employee surveillance" |
| `/privacy`, `/terms`, `/dpa` | keep | Needs counsel review (spec §Privacy) |
| missing | add | Application audit, PR verification, AI builders, agencies, founders pages (§5) |

## Integrations

| Integration | Code | Mode today | Verified live? |
|---|---|---|---|
| GitHub App | `integrations/github_client.py`, `routers/github_app.py` | HMAC-verified webhooks, installation token | Yes, previous session (test repo). Checks API not implemented. |
| Anthropic | `integrations/llm_client.py` | Structured JSON output | Yes, previous session. No cost ledger. |
| Embeddings / pgvector | `llm_client.embed_text`, `evidence_items.embedding` | Cosine search + FTS fallback | Tested in pytest |
| Stripe | `routers/billing.py` | Signed webhooks | **No** (no keys) |
| Paystack | `routers/billing.py` | HMAC webhook | **No** |
| Resend email | `integrations/email_client.py` | Transactional email | **No** |
| Jira / Linear | `workers/ticket_sync.py` | Sync jobs | **No** |
| Slack | `integrations/slack_client.py` | Bolt app, 501 when unconfigured | **No** |
| SSO (OIDC) / SCIM | `routers/sso*.py`, `routers/scim.py` | Flag-gated | **No** |
| Sentry | `observability.init_sentry` | SDK 3 | **No** (no DSN) |
| Runtime auditor (staging URL probe) | `runtime_auditor.py` | HTTP fetch with SSRF guard (private-IP block, DNS resolve) | **No.** Not a sandboxed browser runner. |

## Feature flags in use (server-enforced, fail closed)

`require_feature_flag(...)` gates: `ai_contribution_tracker`, `ai_tool_cost_tracking`, `code_health_signals`,
`code_provenance`, `cost_capitalization`, `delivery_accuracy`, `delivery_forecast`, `dora_panel`,
`git_efficiency_metrics`, `investment_allocation`, `investment_profile`, `open_integration_framework`,
`pr_autoroute`, `pulse_surveys`, `risk_radar`, `team_goals`, `value_stream_view`, `visual_changelog`,
`workspace_sso`. Plus PR-policy keys `pr_policy_auto_approve`, `pr_policy_labeling`, `pr_policy_reviewer_assignment`.

Migration `e5a9c3d1f702` (Phase 2) seeds every hidden module as an explicit **disabled** row without touching rows that already exist, and adds `standups`, `roi_report`, `multi_repo_view` gates for the three routers that had none. `pr_policy_auto_approve` is retired: `RETIRED_FLAGS` makes it always off, and the operator console refuses to enable it. The web nav (`src/lib/moduleFlags.ts`) shows a flagged page only when the server says it is on.

## Existing tests

| Suite | Files | Tests |
|---|---|---|
| API (`apps/api/tests`) | 36 | 177 |
| Web (`apps/web/src/**/__tests__`) | — | 59 |
| Admin | — | 9 |
| Marketing | — | 15 |
| End-to-end browser tests | none in repo | 0 |
