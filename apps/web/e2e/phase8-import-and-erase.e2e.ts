import { expect, test } from "@playwright/test";
import { apiToken, bearer, signIn } from "./helpers";
import { runSeed } from "./seed";
import { API_URL, loadState } from "./state";

/**
 * R06 and R10 in the real UI against the real API: a history import that
 * failed partway shows what was kept, and erasing a workspace needs the owner,
 * the typed name and the password. Uses its own workspace, which it erases.
 */
test.describe.configure({ mode: "serial" });

const state = loadState();
const { erase_owner: owner, erase_admin: admin } = state.users;
// The specs before this one use up the 20 sign-ins per 5 minutes allowed per IP.
test.beforeAll(() => runSeed("reset-login-limits"));

const SHOTS = process.env.E2E_SCREENSHOTS;

test("a partly failed import shows the commits it kept and offers a retry", async ({ page }) => {
  await signIn(page, owner);
  await page.goto("/onboarding");
  const repo = page.getByRole("list", { name: "Repositories" }).getByRole("listitem").filter({ hasText: state.repo_c });
  await expect(repo.getByText("10 of 25 commits kept")).toBeVisible();
  await expect(repo.getByRole("button", { name: /retry/i })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/onboarding.png`, fullPage: true });
});

test("an admin is not offered erasure and the API refuses it", async ({ page, request }) => {
  await signIn(page, admin);
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Settings", exact: true })).toBeVisible();
  await expect(page.getByText("Average standup length")).toBeVisible();
  await expect(page.getByRole("button", { name: "Permanently Erase Workspace" })).toHaveCount(0);
  const res = await request.post(`${API_URL}/settings/workspace/erase`, {
    headers: bearer(await apiToken(request, admin)),
    data: { confirm_workspace_name: "E2E Gamma", password: admin.password },
  });
  expect(res.status()).toBe(403);
});

test("the owner erases the workspace with its name and password", async ({ page, request }) => {
  await signIn(page, owner);
  await page.goto("/settings");
  const erase = page.getByRole("button", { name: "Permanently Erase Workspace" });
  await erase.scrollIntoViewIfNeeded();
  await expect(erase).toBeDisabled();
  await page.getByLabel(/Type the workspace name/).fill("E2E Gamm");
  await expect(erase).toBeDisabled();
  await page.getByLabel(/Type the workspace name/).fill("E2E Gamma");

  await page.getByLabel("Your password").fill("not-the-password");
  await erase.click();
  const denied = page.getByRole("alert").filter({ hasText: /password/i });
  await expect(denied).toBeVisible();
  await expect(denied).not.toContainText(/API|\{|403/); // plain words, not the raw response
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/erase-denied.png` });

  await page.getByLabel("Your password").fill(owner.password);
  await erase.click();
  await page.waitForURL(/\/login/);
  const again = await request.post(`${API_URL}/auth/login`, { data: { email: owner.email, password: owner.password } });
  expect(again.status()).toBe(401); // the account is gone
});
