import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { TrialBanner } from "../TrialBanner";

const mockGetSubscription = vi.fn();

vi.mock("@/lib/api", () => ({
  api: {
    getSubscription: (...args: unknown[]) => mockGetSubscription(...args),
  },
}));

vi.mock("@/lib/auth", () => ({
  getAccessToken: () => "tok",
  bootstrapSession: async () => "tok",
}));

describe("TrialBanner", () => {
  beforeEach(() => {
    mockGetSubscription.mockReset();
  });

  it("links past-due workspaces directly to /billing", async () => {
    mockGetSubscription.mockResolvedValue({
      id: "sub-1",
      workspace_id: "w-1",
      plan_tier: "team",
      status: "past_due",
      payment_provider: "stripe",
      current_period_end: null,
      trial_ends_at: null,
      has_active_access: true,
    });

    render(<TrialBanner />);

    await waitFor(() =>
      expect(screen.getByText(/Your last payment failed/)).toBeInTheDocument(),
    );
    const link = screen.getByRole("link", { name: "Update payment" });
    expect(link).toHaveAttribute("href", "/billing");
  });

  it("renders active trial countdown banner with link to /subscribe", async () => {
    const future = new Date(Date.now() + 30 * 60 * 60 * 1000).toISOString();
    mockGetSubscription.mockResolvedValue({
      id: "sub-1",
      workspace_id: "w-1",
      plan_tier: "free",
      status: "trialing",
      payment_provider: null,
      current_period_end: null,
      trial_ends_at: future,
      has_active_access: true,
    });

    render(<TrialBanner />);

    await waitFor(() => expect(screen.getByText(/Free trial —/)).toBeInTheDocument());
    expect(screen.getByRole("link", { name: "Subscribe now" })).toHaveAttribute("href", "/subscribe");
  });
});
