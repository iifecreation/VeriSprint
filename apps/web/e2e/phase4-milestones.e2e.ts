import { expect, test, type Page } from "@playwright/test";
import { apiToken, bearer, signIn } from "./helpers";
import { API_URL, loadState } from "./state";

/**
 * Phase 4 (VS-07, A14, A15) in the real UI against the real API: a milestone
 * is created and shared with a client, a developer submits a commit, a
 * reviewer requests changes, the developer disputes, the reviewer rechecks
 * (both checks kept), the client sees redacted evidence and comments, and
 * revoking the client's access removes the milestone and its PDF.
 */
test.describe.configure({ mode: "serial" });

const state = loadState();
const NAME = `Milestone payments ${Date.now()}`;
let milestoneId = "";

async function openMilestone(page: Page) {
  await page.goto("/assurance");
  await page.getByRole("list", { name: "Milestones" }).getByRole("button", { name: new RegExp(NAME) }).click();
  await expect(page.getByRole("list", { name: "Milestone history" })).toBeVisible();
}

test("owner creates a milestone and shares it with the client", async ({ page, request }) => {
  await signIn(page, state.users.owner);
  await page.goto("/assurance");
  await page.getByPlaceholder("Milestone name…").fill(NAME);
  await page.getByPlaceholder("Contract reference (optional)").fill("SOW-12 §3");
  await page.getByRole("button", { name: "Create milestone" }).click();
  await expect(page.getByRole("heading", { name: NAME })).toBeVisible();

  await page.getByPlaceholder("client@company.com").fill(state.users.client.email);
  await page.getByRole("button", { name: "Share", exact: true }).click();
  await expect(page.getByText(`Shared with ${state.users.client.email}`)).toBeVisible();

  const list = await request.get(`${API_URL}/assurance/projects/${state.project_a}/milestones`,
    { headers: bearer(await apiToken(request, state.users.owner)) });
  milestoneId = ((await list.json()) as { id: string; name: string }[]).find((m) => m.name === NAME)!.id;
  expect(milestoneId).toBeTruthy();
});

test("developer submits a commit and it is checked", async ({ page }) => {
  await signIn(page, state.users.developer);
  await openMilestone(page);
  await page.getByPlaceholder("Commit SHA (at least 7 characters)").fill(state.delivery_sha.slice(0, 10));
  await page.getByRole("button", { name: "Submit and check" }).click();
  const subs = page.getByRole("list", { name: "Submissions" });
  await expect(subs.getByText(state.delivery_sha.slice(0, 12))).toBeVisible();
  await expect(subs.getByText(/Check 1:/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Record decision" })).toHaveCount(0); // not a reviewer
});

test("reviewer requests changes with a reason", async ({ page }) => {
  await signIn(page, state.users.reviewer);
  await openMilestone(page);
  await page.getByLabel("Decision", { exact: true }).selectOption("changes_requested");
  await page.getByLabel("Reason for the decision").fill("Refunds aren't part of this delivery yet.");
  await page.getByRole("button", { name: "Record decision" }).click();
  await expect(page.getByText("Decision: Changes requested")).toBeVisible();
  await expect(page.getByText("Refunds aren't part of this delivery yet.")).toBeVisible();
});

test("developer disputes and asks for a recheck", async ({ page }) => {
  await signIn(page, state.users.developer);
  await openMilestone(page);
  await page.getByLabel("Reason for the dispute").fill("Refunds were moved to milestone 4 in the SOW.");
  await page.getByRole("button", { name: "Dispute", exact: true }).click();
  await expect(page.getByRole("list", { name: "Milestone history" }).getByText("Recheck requested", { exact: true })).toBeVisible();
});

test("reviewer runs the recheck; the first check is kept", async ({ page }) => {
  await signIn(page, state.users.reviewer);
  await openMilestone(page);
  await page.getByPlaceholder(/reason for running it/).fill("Contractor disputes the scope of this milestone.");
  await page.getByRole("button", { name: "Run recheck" }).click();
  const subs = page.getByRole("list", { name: "Submissions" });
  await expect(subs.getByText(/Check 2:/)).toBeVisible();
  await expect(subs.getByText(/Check 1:/)).toBeVisible();
  await page.reload();
  await openMilestone(page);
  await expect(page.getByRole("list", { name: "Submissions" }).getByText(/Check 2:/)).toBeVisible();
});

test("client lands in the client area, sees redacted evidence and comments", async ({ page }) => {
  await signIn(page, state.users.client);
  await expect(page).toHaveURL(/\/client$/);
  await page.getByRole("list", { name: "Shared milestones" }).getByRole("button", { name: new RegExp(NAME) }).click();
  await expect(page.getByText("Refunds were moved to milestone 4 in the SOW.")).toBeVisible();
  await expect(page.getByText(`Shared with ${state.users.client.email}`)).toHaveCount(0); // sharing events stay internal
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download PDF" }).first().click();
  expect((await download).suggestedFilename()).toMatch(/^milestone-report-v\d+\.pdf$/);
  await page.getByPlaceholder("Add a comment…").fill("Thanks, agreed on moving refunds.");
  await page.getByRole("button", { name: "Comment" }).click();
  await expect(page.getByText("Thanks, agreed on moving refunds.")).toBeVisible();
});

test("revoking the client's access removes the milestone and its PDF", async ({ page, request }) => {
  const client = await apiToken(request, state.users.client);
  const detail = await request.get(`${API_URL}/client/milestones/${milestoneId}`, { headers: bearer(client) });
  const checkId = (await detail.json()).submissions[0].checks[0].id as string;

  await signIn(page, state.users.owner);
  await openMilestone(page);
  await page.getByRole("button", { name: "Revoke" }).click();
  await expect(page.getByText(`Access for ${state.users.client.email} revoked.`)).toBeVisible();

  for (const path of [`/client/milestones/${milestoneId}`, `/client/milestones/${milestoneId}/checks/${checkId}/pdf`]) {
    expect((await request.get(`${API_URL}${path}`, { headers: bearer(client) })).status()).toBe(404);
  }
  const outsider = await apiToken(request, state.users.other_owner);
  expect((await request.get(`${API_URL}/milestones/${milestoneId}`, { headers: bearer(outsider) })).status()).toBe(404);

  await page.context().clearCookies();
  await signIn(page, state.users.client);
  await expect(page.getByText("Nothing shared with you yet")).toBeVisible();
});
