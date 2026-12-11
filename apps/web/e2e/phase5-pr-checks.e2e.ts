import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";
import { API_URL, loadState } from "./state";

/**
 * Phase 5 (A10, A11) through the real API and UI: a CI/agent check for PR #12
 * is tied to its head SHA; the same check again is reused, not re-run; a check
 * at a new head makes the earlier one stale, and the workspace UI shows that.
 */
const state = loadState();

test("a PR check goes stale when the PR head changes, and the UI says so", async ({ page, request }) => {
  const headers = { "X-VeriSprint-Token": state.agent_token };
  const head1 = "1".repeat(40);
  const head2 = "2".repeat(40);
  const body = { repo_full_name: state.repo_a, pr_number: 12, claims: ["Card payments at checkout"] };

  const first = await request.post(`${API_URL}/assurance/agent/check`, { headers, data: { ...body, commit_sha: head1 } });
  expect(first.status()).toBe(200);
  const r1 = await first.json();
  expect(r1.status).toBe("current");
  const again = await (await request.post(`${API_URL}/assurance/agent/check`, { headers, data: { ...body, commit_sha: head1 } })).json();
  expect(again.reused).toBe(true);
  expect(again.check_id).toBe(r1.check_id);
  const second = await (await request.post(`${API_URL}/assurance/agent/check`, { headers, data: { ...body, commit_sha: head2 } })).json();
  expect(second.superseded_runs).toBe(1);

  await signIn(page, state.users.viewer);
  await page.goto("/assurance");
  const list = page.getByRole("list", { name: "PR checks" });
  await expect(list.getByText("Stale")).toBeVisible();
  await expect(list.getByText("Current")).toBeVisible();
  await expect(list.getByText(`Now at ${head2.slice(0, 12)}`, { exact: false })).toBeVisible();
  await expect(list.getByText(/Not published|recorded in VeriSprint only|isn't enabled yet/).first()).toBeVisible();
});
