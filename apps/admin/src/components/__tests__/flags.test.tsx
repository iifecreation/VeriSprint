import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import FeatureFlagsControlPage from "@/app/(dashboard)/flags/page";

const mockListFlags = vi.fn();
const mockUpdateFlag = vi.fn();

vi.mock("@/lib/api", () => ({
  api: {
    adminListFlags: (...args: unknown[]) => mockListFlags(...args),
    adminUpdateFlag: (...args: unknown[]) => mockUpdateFlag(...args),
    adminCreateFlag: vi.fn(),
  },
}));

describe("Operator FeatureFlagsControlPage", () => {
  beforeEach(() => {
    mockListFlags.mockReset();
    mockUpdateFlag.mockReset();
    mockUpdateFlag.mockResolvedValue({});
  });

  afterEach(() => {
    cleanup();
  });

  it("filters flags and enables all disabled core SEI flags with Enable SEI Pack", async () => {
    mockListFlags.mockResolvedValue([
      {
        id: "f-dora",
        key: "dora_panel",
        description: "DORA metrics panel",
        enabled_globally: false,
        enabled_workspace_ids: [],
        min_plan_tier: null,
        updated_at: "2026-12-09T12:00:00Z",
      },
      {
        id: "f-eff",
        key: "git_efficiency_metrics",
        description: "Cycle time breakdown",
        enabled_globally: false,
        enabled_workspace_ids: [],
        min_plan_tier: null,
        updated_at: "2026-12-09T12:00:00Z",
      },
      {
        id: "f-sso",
        key: "workspace_sso",
        description: "Enterprise OIDC",
        enabled_globally: true,
        enabled_workspace_ids: [],
        min_plan_tier: null,
        updated_at: "2026-12-09T12:00:00Z",
      },
    ]);

    render(<FeatureFlagsControlPage />);

    await waitFor(() => expect(screen.getByText("dora_panel")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Enable SEI Pack (2)" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "restricted" }));
    expect(screen.getByText("dora_panel")).toBeInTheDocument();
    expect(screen.queryByText("workspace_sso")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Enable SEI Pack (2)" }));
    await waitFor(() => expect(mockUpdateFlag).toHaveBeenCalledTimes(2));
    expect(mockUpdateFlag).toHaveBeenCalledWith("f-dora", { enabled_globally: true });
    expect(mockUpdateFlag).toHaveBeenCalledWith("f-eff", { enabled_globally: true });
  });
});
