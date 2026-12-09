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

import SubscribePage from "@/app/(app)/subscribe/page";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("SubscribePage logout", () => {
  it("calls logout() and navigates to /login when Log out is clicked", async () => {
    render(<SubscribePage />);

    const logoutBtn = await screen.findByRole("button", { name: "Log out" });
    fireEvent.click(logoutBtn);

    await waitFor(() => {
      expect(logoutMock).toHaveBeenCalledTimes(1);
      expect(pushMock).toHaveBeenCalledWith("/login");
    });
  });
});
