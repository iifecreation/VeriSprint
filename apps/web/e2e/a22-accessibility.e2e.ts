import { writeFileSync, mkdirSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { signIn } from "./helpers";
import { loadState } from "./state";

/**
 * A22: automated WCAG 2.2 A/AA checks (axe-core) on the primary journeys,
 * keyboard-only sign-in, and phone-width layout. Automated checks find only
 * part of WCAG issues; a manual screen-reader pass is still needed.
 */
const state = loadState();
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function scan(page: Page, name: string) {
  const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  const summary = results.violations.map((v) => ({
    id: v.id, impact: v.impact, help: v.help, count: v.nodes.length,
    targets: v.nodes.slice(0, 8).map((n) => {
      const d = (n.any[0]?.data ?? {}) as { fgColor?: string; bgColor?: string; contrastRatio?: number };
      return d.contrastRatio ? `${n.target.join(" ")} [${d.fgColor} on ${d.bgColor} = ${d.contrastRatio}]` : n.target.join(" ");
    }),
  }));
  mkdirSync("test-results/a11y", { recursive: true });
  writeFileSync(`test-results/a11y/${name}.json`, JSON.stringify(summary, null, 2));
  return summary;
}

/** The app polls in the background, so "network idle" never comes; wait for
 * loading placeholders to clear instead. */
async function settled(page: Page) {
  await page.waitForLoadState("load");
  await page.waitForFunction(() => !document.querySelector('[aria-busy="true"]'), null, { timeout: 15_000 });
  // Let entrance fades finish so contrast is measured on final colors (infinite
  // decorative pulses are ignored).
  await page.waitForFunction(() => document.getAnimations()
    .filter((a) => a.effect?.getTiming().iterations !== Infinity)
    .every((a) => a.playState !== "running"), null, { timeout: 15_000 });
}

const INTERNAL = ["/dashboard", "/assurance", "/reports", "/billing", "/settings", "/team"];

test("sign-in page has no WCAG A/AA violations and works with the keyboard alone", async ({ page }) => {
  await page.goto("/login");
  await settled(page);
  expect(await scan(page, "login")).toEqual([]);
  await page.keyboard.press("Tab");
  // Tab until the email field has focus, type, tab to password, type, Enter submits.
  for (let i = 0; i < 15 && !(await page.getByPlaceholder("you@company.com").evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press("Tab");
  }
  await page.keyboard.type(state.users.viewer.email);
  for (let i = 0; i < 5 && !(await page.getByPlaceholder("Enter your password").evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press("Tab");
  }
  await page.keyboard.type(state.users.viewer.password);
  await page.keyboard.press("Enter");
  await page.waitForURL((u) => !u.pathname.startsWith("/login"));
});

// One sign-in for all internal pages: the login rate limit (10 per email per
// 15 minutes) is shared with the rest of the suite.
test("internal pages have no WCAG A/AA violations, and fit a phone screen", async ({ page }) => {
  test.setTimeout(90_000);
  await signIn(page, state.users.owner);
  const found: Record<string, unknown[]> = {};
  for (const path of INTERNAL) {
    await page.goto(path);
    await settled(page);
    const v = await scan(page, path.slice(1));
    if (v.length) found[path] = v;
  }
  expect(found).toEqual({});

  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/assurance");
  await settled(page);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test("client area has no WCAG A/AA violations", async ({ page }) => {
  await signIn(page, state.users.client);
  await page.waitForURL(/\/client/);
  await settled(page);
  expect(await scan(page, "client")).toEqual([]);
});
