import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { CommandPalette } from "../CommandPalette";

const mockPush = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
}));

vi.mock("@/lib/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/auth")>()),
  decodeAccessTokenClaims: () => ({ sub: "u1", workspace_id: "w1", role: "workspace_admin" }),
}));

let moduleFlags: Record<string, boolean> | null = {};
vi.mock("@/lib/moduleFlags", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/moduleFlags")>()),
  useModuleFlags: () => moduleFlags,
}));

describe("CommandPalette", () => {
  beforeEach(() => {
    mockPush.mockReset();
    HTMLDialogElement.prototype.showModal = vi.fn(function (this: HTMLDialogElement) {
      this.open = true;
    });
    HTMLDialogElement.prototype.close = vi.fn(function (this: HTMLDialogElement) {
      this.open = false;
    });
  });

  it("opens palette and matches SEI keyword aliases like capex and cycle time", () => {
    moduleFlags = { cost_capitalization: true, dora_panel: true };
    render(<CommandPalette />);

    fireEvent.click(screen.getByRole("button", { name: "Open quick navigation (⌘K)" }));
    const searchInput = screen.getByPlaceholderText("Jump to a dashboard page, tool, or report…");

    fireEvent.change(searchInput, { target: { value: "capex" } });
    expect(screen.getByText("Allocation & CapEx")).toBeInTheDocument();
    expect(screen.queryByText("DORA & Flow")).not.toBeInTheDocument();

    fireEvent.change(searchInput, { target: { value: "cycle time" } });
    expect(screen.getByText("DORA & Flow")).toBeInTheDocument();

    fireEvent.keyDown(searchInput, { key: "Enter" });
    expect(mockPush).toHaveBeenCalledWith("/insights");
  });

  it("never offers a hidden module, even by keyword", () => {
    moduleFlags = { dora_panel: false, cost_capitalization: false };
    render(<CommandPalette />);
    fireEvent.click(screen.getByRole("button", { name: "Open quick navigation (⌘K)" }));
    const searchInput = screen.getByPlaceholderText("Jump to a dashboard page, tool, or report…");

    fireEvent.change(searchInput, { target: { value: "capex" } });
    expect(screen.queryByText("Allocation & CapEx")).not.toBeInTheDocument();
    fireEvent.change(searchInput, { target: { value: "standup" } });
    expect(screen.queryByText("Standups")).not.toBeInTheDocument();
    // Core assurance pages are never flag-gated.
    fireEvent.change(searchInput, { target: { value: "verification" } });
    expect(screen.getByText("Verification Hub")).toBeInTheDocument();
  });
});
