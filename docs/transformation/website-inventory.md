# VeriSprint 2.0 Public Website — Discovery & Implementation Inventory

- **Date:** 2026-12-16
- **Workspace:** `apps/marketing` (Next.js `16.5.0`, React `19.2.8`, Tailwind CSS v4, TypeScript 5, Vitest 5.1.2)
- **Dependency diff:** Zero new packages added. All required libraries (`lucide-react`, `clsx`, `tailwind-merge`, `zod`, `next`, `react`, `vitest`, `@testing-library/react`, `axe-core`, `@playwright/test`) are already pinned in `apps/marketing/package.json`.
- **Authenticated apps preserved untouched:** `apps/web` (dashboard & auth at `NEXT_PUBLIC_APP_URL`), `apps/admin`, and `apps/api`.

## Existing Route Disposition (Keep / Refactor / Redirect / Retire)

| Existing Route | Disposition | Target / Action |
|---|---|---|
| `/` | Refactor | Complete 10-section VeriSprint 2.0 home page |
| `/how-it-works` | Refactor | VeriSprint 2.0 7-section verification workflow |
| `/pricing` | Refactor | Real `GET /pricing-plans` with quote-only fallback while Stripe is on hold |
| `/demo` | Refactor | Real persisted `POST /contact` (`demo_request`) lead form |
| `/contact` | Refactor | Real persisted `POST /contact` lead form with topic selector |
| `/about` | Refactor | VeriSprint 2.0 editorial positioning |
| `/changelog` | Refactor | Honest release record tied to actual repo milestones (P1 gated) |
| `/docs` | Refactor | VeriSprint 2.0 docs hub + 4 sub-pages (`/docs/[slug]`) |
| `/status` | Refactor | Real `GET /health/ready` check + explicit Unknown fallback |
| `/platform` | Redirect (307) | `/product` |
| `/platform/verification-engine` | Redirect (307) | `/product/application-auditor` |
| `/platform/reporting` | Redirect (307) | `/product/evidence-reports` |
| `/platform/risk-automation` | Redirect (307) | `/product/continuous-assurance` |
| `/platform/enterprise` | Redirect (307) | `/trust/compliance` |
| `/platform/team-intelligence` | Redirect (307) | `/product` (retired engineering surveillance) |
| `/platform/team-health` | Redirect (307) | `/product` (retired team health) |
| `/features` | Redirect (307) | `/product` |
| `/features/claimed-vs-shipped` | Redirect (307) | `/product/requirements-verification` |
| `/security` | Redirect (307) | `/trust/security` |
| `/privacy` | Redirect (307) | `/legal/privacy` |
| `/terms` | Redirect (307) | `/legal/terms` |
| `/dpa` | Redirect (307) | `/legal/dpa` |

## Real Backend Public Integration Contracts (Verified)

| Capability | Actual Endpoint / Config | Verified Status |
|---|---|---|
| Contact & Demo lead capture | `POST ${API_BASE_URL}/contact` (`apps/api/app/routers/contact.py`) | **available** — persists to Postgres `contact_messages`, rate-limited, returns persisted ID; email notification best-effort |
| Public pricing catalog | `GET ${API_BASE_URL}/pricing-plans` (`apps/api/app/routers/pricing.py`) | **temporarily_unavailable** for self-serve checkout (Stripe intentionally on hold -> honest quote-only fallback) |
| Service health status | `GET ${API_BASE_URL}/health/ready` (`apps/api/app/main.py`) | **available** — live DB readiness probe; shows explicit `Unknown` if API unreachable |
| Auth handoff | `${APP_URL}/login` (`apps/web`) | **available** — existing login route in `apps/web` |
| GitHub App integration | Configured in `apps/api/.env` (`verisprint`) | **pilot** — installed on test account, missing `checks: write` permission and staging webhook URL |
| Sandboxed runtime auditor | `apps/api/app/runtime_auditor.py` | **planned** — no isolated staging runner provisioned yet |
| Jira / Linear sync | `apps/api/app/integrations/{jira,linear}_client.py` | **planned** — unconfigured in staging/prod; gated P1 |
| MCP / Agent CLI | `apps/api/app/mcp_server.py`, `app/cli_verify.py` | **pilot** — gated P1 until independent benchmark passes |
| Legal documents (`/legal/*`, `/trust/subprocessors`, `/trust/vulnerability-disclosure`) | Drafts in `docs/VeriSprint_Public_Website/pages/` | **draft_legal** — `noindex`, omitted from sitemap, explicit DRAFT legal-review banner until counsel signs off |
