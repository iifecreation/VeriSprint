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
});
