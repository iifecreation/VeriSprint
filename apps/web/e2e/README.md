# Browser E2E suite

Playwright tests that drive the **production web build** against the **real API** and an isolated
**test database**. They cover acceptance A07: a form submission is persisted, survives a reload, and is
limited by role and tenant.

## Run locally

1. A test database with migrations applied (see `apps/api` tests). The seed script refuses any database
   whose name doesn't contain `test`.
2. Build the web app against the API you will run:

       NEXT_PUBLIC_API_BASE_URL=http://localhost:58100 npm run build

3. Export the API environment (`DATABASE_URL`, `VECTOR_DB_URL`, `REDIS_URL`, `JWT_SECRET`) and run:

       E2E_PYTHON=../api/.venv/bin/python npm run test:e2e

   Playwright starts the API (`uvicorn` on 58100) and `next start` (54310), or reuses them if already
   running. Override with `E2E_API_COMMAND`, `E2E_WEB_COMMAND`, `E2E_API_URL`, `E2E_WEB_URL`.
   It uses installed Google Chrome (`E2E_BROWSER_CHANNEL=chrome`); set it to `chromium` after
   `npx playwright install chromium` on machines without Chrome.

   The billing test (`phase6-billing.e2e.ts`) signs Stripe webhooks itself: start the API with
   `STRIPE_WEBHOOK_SECRET` set to a throwaway value and pass the same value as
   `E2E_STRIPE_WEBHOOK_SECRET`. Without it the test is skipped. No Stripe account is used.
   The accessibility test (`a22-accessibility.e2e.ts`) runs axe-core WCAG 2.2 A/AA checks; each
   page's findings are written to `test-results/a11y/`.

`global-setup.ts` seeds two workspaces with random per-run passwords via `apps/api/scripts/e2e_seed.py`
and writes them to a state file in the OS temp directory (`E2E_STATE` to override; never inside the
repository). `global-teardown.ts` deletes everything it created.
