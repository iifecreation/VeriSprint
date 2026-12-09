import { describe, it, expect, vi, afterEach } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";

const pushMock = vi.fn();
const logoutMock = vi.fn().mockResolvedValue(undefined);

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

vi.mock("@/lib/auth", () => ({
  logout: () => logoutMock(),
}));

vi.mock("@/lib/api", () => ({
  api: {
    getSubscription: vi.fn().mockRejectedValue(new Error("401")),
    listPricingPlans: vi.fn().mockResolvedValue([]),
    createCheckout: vi.fn(),
  },
}));

import { api } from "@/lib/api";
import SubscribePage from "@/app/(app)/subscribe/page";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("SubscribePage", () => {
  it("calls logout() and navigates to /login when Log out is clicked", async () => {
    render(<SubscribePage />);

    const logoutBtn = await screen.findByRole("button", { name: "Log out" });
    fireEvent.click(logoutBtn);

    await waitFor(() => {
      expect(logoutMock).toHaveBeenCalledTimes(1);
      expect(pushMock).toHaveBeenCalledWith("/login");
    });
  });

  it("shows an active access banner and Go to dashboard CTA when workspace has active access", async () => {
    vi.mocked(api.getSubscription).mockResolvedValueOnce({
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
    });

    render(<SubscribePage />);

    expect(await screen.findByText("Your workspace access is active")).toBeInTheDocument();
    const dashboardLink = screen.getByRole("link", { name: /Go to dashboard/i });
    expect(dashboardLink).toHaveAttribute("href", "/dashboard");
  });
});
