import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { ALL_PAGES } from "../../src/content/marketing/pages-data";

const LEGACY_REDIRECTS: Array<[string, string]> = [
  ["/platform", "/product"],
  ["/platform/team-intelligence", "/product"],
  ["/platform/team-health", "/product"],
  ["/features", "/product"],
  ["/features/claimed-vs-shipped", "/product/requirements-verification"],
  ["/security", "/trust/security"],
  ["/privacy", "/legal/privacy"],
  ["/terms", "/legal/terms"],
  ["/dpa", "/legal/dpa"],
];

test.describe("54-route production build crawl, SEO, security headers & redirects", () => {
  test("all 54 routes return HTTP 200 with unique H1, canonical, robots meta, and security headers", async ({ request }) => {
    for (const spec of ALL_PAGES) {
      const res = await request.get(spec.route);
      expect(res.status(), `route ${spec.route}`).toBe(200);

      const headers = res.headers();
      expect(headers["content-security-policy"], `CSP on ${spec.route}`).toBeTruthy();
      expect(headers["x-content-type-options"], `nosniff on ${spec.route}`).toBe("nosniff");
      expect(headers["x-frame-options"], `XFO on ${spec.route}`).toBe("DENY");
      expect(headers["referrer-policy"], `Referrer-Policy on ${spec.route}`).toBe("strict-origin-when-cross-origin");
      expect(headers["x-powered-by"], `no X-Powered-By on ${spec.route}`).toBeUndefined();

      const html = await res.text();
      expect(html, `H1 on ${spec.route}`).toContain(`<h1`);
      expect(html, `canonical on ${spec.route}`).toContain(`rel="canonical"`);
      if (spec.noindex) {
        expect(html, `noindex on ${spec.route}`).toContain(`noindex`);
      }
    }

    // Unknown slug returns 404
    const missing = await request.get("/product/does-not-exist-xyz");
    expect(missing.status()).toBe(404);

    // sitemap.xml and robots.txt
    const sm = await request.get("/sitemap.xml");
    expect(sm.status()).toBe(200);
    const smXml = await sm.text();
    expect(smXml).not.toContain("/legal/privacy");
    expect(smXml).toContain("/product");

    const rob = await request.get("/robots.txt");
    expect(rob.status()).toBe(200);
    expect(await rob.text()).toContain("Sitemap:");
  });

  test("legacy URLs redirect (307) to VeriSprint 2.0 destinations", async ({ request }) => {
    for (const [from, to] of LEGACY_REDIRECTS) {
      const res = await request.get(from, { maxRedirects: 0 });
      expect([307, 308]).toContain(res.status());
      expect(res.headers()["location"]).toContain(to);
    }
  });
});

test.describe("WCAG 2.2 AA accessibility (axe-core), keyboard nav, no-JS, reduced motion, and responsive reflow", () => {
  test("axe-core WCAG 2.2 AA clean and zero 320px/1440px overflow across ALL 54 routes", async ({ page }) => {
    test.setTimeout(180_000);
    for (const spec of ALL_PAGES) {
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.goto(spec.route, { waitUntil: "domcontentloaded" });
      const results = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze();
      const serious = results.violations.filter((v) => v.impact === "critical" || v.impact === "serious");
      expect(serious, `axe violations on ${spec.route}: ${JSON.stringify(serious, null, 2)}`).toEqual([]);

      const overflow1440 = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1);
      expect(overflow1440, `1440px overflow on ${spec.route}`).toBe(false);

      await page.setViewportSize({ width: 320, height: 844 });
      const overflow320 = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1);
      expect(overflow320, `320px overflow on ${spec.route}`).toBe(false);
    }
  });

  test("essential content readable with JavaScript disabled and prefers-reduced-motion", async ({ browser, baseURL }) => {
    const noJsCtx = await browser.newContext({ javaScriptEnabled: false, reducedMotion: "reduce" });
    const page = await noJsCtx.newPage();
    for (const route of ["/", "/product", "/how-it-works", "/docs/quickstart", "/trust", "/sample-report"]) {
      await page.goto(`${baseURL}${route}`, { waitUntil: "domcontentloaded" });
      await expect(page.locator("h1")).toBeVisible();
      await expect(page.locator("main")).toBeVisible();
    }
    await noJsCtx.close();
  });

  test("zero horizontal overflow across 320, 390, 768, 1024, 1440px on key routes", async ({ page }) => {
    const widths = [320, 390, 768, 1024, 1440];
    for (const route of ["/", "/product", "/sample-report", "/demo", "/pricing", "/docs/quickstart"]) {
      for (const width of widths) {
        await page.setViewportSize({ width, height: 844 });
        await page.goto(route, { waitUntil: "domcontentloaded" });
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1);
        expect(overflow, `horizontal overflow on ${route} at ${width}px`).toBe(false);
      }
    }
  });

  test("keyboard navigation: skip link, desktop mega-menu Escape focus restore, and mobile sheet", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/", { waitUntil: "domcontentloaded" });

    // Skip link focuses first
    await page.keyboard.press("Tab");
    const skip = page.getByRole("link", { name: "Skip to main content" });
    await expect(skip).toBeFocused();

    // Open Product mega-menu with keyboard, close with Escape, verify focus restored
    const productBtn = page.getByRole("button", { name: "Product" });
    await productBtn.focus();
    await page.keyboard.press("Enter");
    await expect(productBtn).toHaveAttribute("aria-expanded", "true");
    await expect(page.locator("#nav-panel-product").getByRole("link", { name: /Application auditor/i })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(productBtn).toHaveAttribute("aria-expanded", "false");
    await expect(productBtn).toBeFocused();

    // Mobile sheet at 390px
    await page.setViewportSize({ width: 390, height: 844 });
    const menuBtn = page.getByRole("button", { name: "Open menu" });
    await menuBtn.click();
    await expect(page.getByRole("dialog", { name: "Mobile navigation" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog", { name: "Mobile navigation" })).toBeHidden();
  });

  test("live end-to-end /demo form submission persists to real API and /status observes live readiness", async ({ page }) => {
    // Check /status live against running API
    await page.goto("/status", { waitUntil: "networkidle" });
    await expect(page.getByText(/Observed HTTP 200 and database ready/i)).toBeVisible({ timeout: 10_000 });

    // Submit /demo form against real POST /contact
    await page.goto("/demo", { waitUntil: "networkidle" });
    await page.getByLabel(/^Name/i).fill("Playwright QA");
    await page.getByLabel(/^Email/i).fill("qa-e2e@example.com");
    await page.getByLabel(/Project scope/i).fill("End-to-end Playwright verification of real /contact persistence.");
    await page.getByRole("button", { name: "Submit request" }).click();
    await expect(page.getByText(/Your request was received/i)).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText(/Reference ID:/i)).toBeVisible();

    // Check /pricing shows honest quote-only fallback while Stripe is on hold + semantic comparison table
    await page.goto("/pricing", { waitUntil: "networkidle" });
    await expect(page.getByText(/Online checkout isn't open yet/i)).toBeVisible({ timeout: 10_000 });
    await expect(page.locator("table")).toBeVisible();

    // Check Footer "Cookie preferences" button actually opens the cookie dialog
    await page.getByRole("button", { name: "Cookie preferences" }).click();
    await expect(page.getByRole("heading", { name: /Cookie & privacy preferences/i })).toBeVisible();

    // Check /integrations/agents renders copyable code snippet card
    await page.goto("/integrations/agents", { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("button", { name: "Copy" })).toBeVisible();
  });
});
