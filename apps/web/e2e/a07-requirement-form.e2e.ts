import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { API_URL, loadState, type Creds } from "./state";

/**
 * Acceptance A07: a button that submits a form persists the record, the record
 * survives a reload, and role and tenant are enforced, in the real UI against
 * the real API. Runs in order: later checks read what the first one created.
 */
test.describe.configure({ mode: "serial" });

const state = loadState();
const TITLE = `Refunds within 14 days ${Date.now()}`;

async function signIn(page: Page, who: Creds) {
  await page.goto("/login");
  await page.getByPlaceholder("you@company.com").fill(who.email);
  await page.getByPlaceholder("Enter your password").fill(who.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"));
  const reject = page.getByRole("button", { name: "Reject non-essential" });
  if (await reject.isVisible().catch(() => false)) await reject.click();
}

async function apiToken(request: APIRequestContext, who: Creds): Promise<string> {
  const res = await request.post(`${API_URL}/auth/login`, { data: { email: who.email, password: who.password } });
  expect(res.status()).toBe(200);
  return (await res.json()).access_token as string;
}

async function requirementTitles(request: APIRequestContext, token: string, projectId: string) {
  const res = await request.get(`${API_URL}/assurance/projects/${projectId}`, { headers: { Authorization: `Bearer ${token}` } });
  return { status: res.status(), titles: res.ok() ? ((await res.json()).requirements as { title: string }[]).map((r) => r.title) : [] };
}

test("owner adds a requirement; it is saved and survives a reload", async ({ page, request }) => {
  await signIn(page, state.users.owner);
  await page.goto("/assurance");
  await expect(page.getByText("Card payments at checkout")).toBeVisible();

  await page.getByPlaceholder("Add requirement title…").fill(TITLE);
  await page.getByPlaceholder("Acceptance criteria / expected behavior…").fill("Refund is issued to the original card");
  await page.getByLabel("Requirement category").selectOption("billing");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText(TITLE)).toBeVisible();

  await page.reload();
  await expect(page.getByText(TITLE)).toBeVisible();

  // Stored server-side, not just in page state.
  const token = await apiToken(request, state.users.owner);
  expect((await requirementTitles(request, token, state.project_a)).titles).toContain(TITLE);
});

test("viewer sees the record but is offered no form, and the API refuses the write", async ({ page, request }) => {
  await signIn(page, state.users.viewer);
  await page.goto("/assurance");
  await expect(page.getByText(TITLE)).toBeVisible();
  await expect(page.getByText("You have read-only access.")).toBeVisible();
  await expect(page.getByPlaceholder("Add requirement title…")).toHaveCount(0);

  const token = await apiToken(request, state.users.viewer);
  const write = await request.post(`${API_URL}/assurance/projects/${state.project_a}/requirements`, {
    headers: { Authorization: `Bearer ${token}` }, data: { title: "Viewer sneaks one in", description: "" },
  });
  expect(write.status()).toBe(403);
  expect((await requirementTitles(request, token, state.project_a)).titles).not.toContain("Viewer sneaks one in");
});

test("another workspace can't see or change the record", async ({ page, request }) => {
  await signIn(page, state.users.other_owner);
  await page.goto("/assurance");
  await expect(page.getByText("Beta secret roadmap item")).toBeVisible();
  await expect(page.getByText(TITLE)).toHaveCount(0);
  await expect(page.getByText("Alpha checkout")).toHaveCount(0);

  const token = await apiToken(request, state.users.other_owner);
  const read = await requirementTitles(request, token, state.project_a);
  expect([403, 404]).toContain(read.status);
  const write = await request.post(`${API_URL}/assurance/projects/${state.project_a}/requirements`, {
    headers: { Authorization: `Bearer ${token}` }, data: { title: "Cross-tenant write", description: "" },
  });
  expect([403, 404]).toContain(write.status());

  const ownerToken = await apiToken(request, state.users.owner);
  expect((await requirementTitles(request, ownerToken, state.project_a)).titles).not.toContain("Cross-tenant write");
});
