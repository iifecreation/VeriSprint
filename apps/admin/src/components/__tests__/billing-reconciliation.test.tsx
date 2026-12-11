import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";

const mocks = vi.hoisted(() => ({ recon: vi.fn() }));
vi.mock("@/lib/api", () => ({ api: { adminBillingReconciliation: () => mocks.recon() } }));

import { BillingReconciliationCard } from "../BillingReconciliationCard";

afterEach(cleanup);

describe("BillingReconciliationCard", () => {
  it("lists mismatches and says plainly when Stripe wasn't compared", async () => {
    mocks.recon.mockResolvedValue({
      checked_at: "2026-12-11T10:00:00Z", workspaces_checked: 3, provider_check: "not_configured",
      items: [
        { kind: "paid_without_subscription", detail: "Workspace is on growth but its subscription is canceled.",
          workspace_id: "w1", workspace_name: "Acme" },
        { kind: "unprocessed_webhook", detail: "stripe invoice.paid (evt_1) is failed: boom", workspace_id: null, workspace_name: null },
      ],
    });
    render(<BillingReconciliationCard />);
    expect(await screen.findByText("Paid tier without a live subscription")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Acme" })).toHaveAttribute("href", "/workspaces/w1");
    expect(screen.getByText(/Not compared with Stripe/)).toBeInTheDocument();
    expect(screen.getByText("Payment webhook not processed")).toBeInTheDocument();
  });

  it("shows an error instead of an empty report when the request fails", async () => {
    mocks.recon.mockRejectedValue(new Error("Server unreachable"));
    render(<BillingReconciliationCard />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Server unreachable");
    expect(screen.queryByText("No mismatches found.")).toBeNull();
  });
});
