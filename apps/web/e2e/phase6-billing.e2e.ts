import { createHmac, randomBytes } from "node:crypto";
import { expect, test, type APIRequestContext } from "@playwright/test";
import { signIn } from "./helpers";
import { API_URL, loadState } from "./state";

/**
 * Phase 6 (A17) through the real API and UI: signed Stripe webhooks arrive out
 * of order and twice; the newest state wins, and the owner sees the failed
 * payment's grace deadline on the billing page.
 *
 * Signed with a throwaway local secret that the test API was started with
 * (E2E_STRIPE_WEBHOOK_SECRET). No Stripe account is involved.
 */
const state = loadState();
const secret = process.env.E2E_STRIPE_WEBHOOK_SECRET ?? "";

function signed(body: object) {
  const payload = JSON.stringify(body);
  const ts = Math.floor(Date.now() / 1000);
  const v1 = createHmac("sha256", secret).update(`${ts}.${payload}`).digest("hex");
  return { data: payload, headers: { "stripe-signature": `t=${ts},v1=${v1}`, "content-type": "application/json" } };
}

function event(type: string, status: string, created: number) {
  const sub = state.stripe_subscription_id;
  const cus = state.stripe_customer_id;
  const object = type === "invoice.payment_failed"
    ? { id: `in_e2e_${randomBytes(4).toString("hex")}`, object: "invoice", customer: cus, subscription: sub }
    : { id: sub, object: "subscription", customer: cus, status };
  return { id: `evt_e2e_${randomBytes(6).toString("hex")}`, object: "event", type, created, data: { object } };
}

async function send(request: APIRequestContext, body: object) {
  return request.post(`${API_URL}/billing/webhook`, signed(body));
}

test("out-of-order payment webhooks keep the newest state, and the owner sees the grace deadline", async ({ page, request }) => {
  test.skip(!secret, "E2E_STRIPE_WEBHOOK_SECRET not set (the test API must be started with the same value)");
  const t = Math.floor(Date.now() / 1000) - 600;

  const active = event("customer.subscription.updated", "active", t);
  expect((await send(request, active)).status()).toBe(200);
  expect(await (await send(request, active)).json()).toEqual({ received: true, duplicate: true });
  expect((await send(request, event("invoice.payment_failed", "", t + 10))).status()).toBe(200);
  // An "active" from before the failure, delivered late, must not clear it.
  expect((await send(request, event("customer.subscription.updated", "active", t + 5))).status()).toBe(200);

  const forged = event("customer.subscription.updated", "active", t + 20);
  const bad = await request.post(`${API_URL}/billing/webhook`, {
    data: JSON.stringify(forged), headers: { "stripe-signature": `t=${t},v1=${"0".repeat(64)}`, "content-type": "application/json" },
  });
  expect(bad.status()).toBe(400);

  await signIn(page, state.users.owner);
  await page.goto("/billing");
  await expect(page.getByRole("alert").filter({ hasText: "last payment failed" })).toContainText("Access continues until");
  await expect(page.getByText("Access active")).toBeVisible();
  await expect(page.getByText("past due", { exact: false }).first()).toBeVisible();
});
