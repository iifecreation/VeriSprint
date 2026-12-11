import { describe, expect, it, vi, afterEach } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";

vi.mock("@/lib/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/auth")>()),
  useAccessTokenClaims: () => ({ role: "workspace_admin", workspace_id: "ws-1", sub: "u-1" }),
}));

vi.mock("@/lib/api", () => ({
  api: {
    getSubscription: vi.fn().mockResolvedValue({
      id: "sub-1",
      workspace_id: "ws-1",
      plan_tier: "free",
      status: "trialing",
      mrr: 0,
      payment_provider: "stripe",
      renewed_at: null,
      created_at: "2026-12-09T00:00:00Z",
      trial_ends_at: "2026-12-11T14:00:00Z",
      has_active_access: true,
    }),
    listPricingPlans: vi.fn().mockResolvedValue([
      { tier: "team", name: "Team", price_usd: 15, billing_interval: "month", is_active: true, has_stripe_price: true, has_paystack_plan: false },
      { tier: "growth", name: "Growth", price_usd: 49, billing_interval: "month", is_active: true, has_stripe_price: true, has_paystack_plan: false },
      // Active but not connected to any payment product — must not be offered.
      { tier: "agency", name: "Agency", price_usd: 99, billing_interval: "month", is_active: true, has_stripe_price: false, has_paystack_plan: false },
    ]),
    createCheckout: vi.fn(),
    createBillingPortal: vi.fn(),
  },
}));

import BillingPage from "@/app/(app)/billing/page";
import { api } from "@/lib/api";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("BillingPage", () => {
  it("renders current workspace subscription record, status, and upgrade options", async () => {
    render(<BillingPage />);

    expect(await screen.findByText("Free")).toBeInTheDocument();
    expect(screen.getByText("Access active")).toBeInTheDocument();
    expect(screen.getByText("sub-1")).toBeInTheDocument();
    expect(screen.getByText("Team")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upgrade to Team" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Upgrade to Agency" })).not.toBeInTheDocument();
  });

  it("warns about a failed payment with the grace deadline, then that access has ended", async () => {
    const base = { id: "sub-2", workspace_id: "ws-1", plan_tier: "growth", status: "past_due", mrr: 49,
      payment_provider: "stripe", renewed_at: null, created_at: "2026-12-01T00:00:00Z", trial_ends_at: null };
    vi.mocked(api.getSubscription).mockResolvedValueOnce({ ...base, has_active_access: true,
      billing_grace_ends_at: "2026-12-18T10:00:00Z" } as never);
    render(<BillingPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/last payment failed\. Access continues until/);
    cleanup();

    vi.mocked(api.getSubscription).mockResolvedValueOnce({ ...base, has_active_access: false,
      billing_grace_ends_at: "2026-12-01T10:00:00Z" } as never);
    render(<BillingPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/grace period has ended/);
    expect(screen.getByText("Access paused")).toBeInTheDocument();
  });
});
