import { defineConfig } from "@playwright/test";

// Browser E2E suite (acceptance A07): the production web build against the
// real API and an isolated *test* database. See e2e/README.md.
const WEB = process.env.E2E_WEB_URL ?? "http://localhost:54310";
const API = process.env.E2E_API_URL ?? "http://localhost:58100";

export default defineConfig({
  testDir: "./e2e",
  testMatch: /.*\.e2e\.ts$/,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  // The assurance page loads several requests before it renders a project.
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  globalSetup: "./e2e/global-setup.ts",
  globalTeardown: "./e2e/global-teardown.ts",
  use: {
    baseURL: WEB,
    channel: process.env.E2E_BROWSER_CHANNEL ?? "chrome",
    headless: true,
    trace: "retain-on-failure",
  },
  webServer: [
    {
      // API on the test database; reused when already running.
      command: process.env.E2E_API_COMMAND ?? "cd ../api && uvicorn app.main:app --port 58100",
      url: `${API}/health`,
      reuseExistingServer: true,
      timeout: 60_000,
    },
    {
      // Requires `NEXT_PUBLIC_API_BASE_URL=<API> npm run build` first.
      command: process.env.E2E_WEB_COMMAND ?? "npx next start --port 54310",
      url: WEB,
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
});
