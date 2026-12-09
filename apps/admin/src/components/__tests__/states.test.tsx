import { describe, it, expect, vi, afterEach, beforeEach } from "vitest";
import { act, cleanup, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { EmptyState, ListSkeleton, PanelGridSkeleton, StatGridSkeleton, TableSkeleton } from "../Skeletons";
import { NetworkBanner } from "../NetworkBanner";

beforeEach(() => {
  Object.defineProperty(window.navigator, "onLine", {
    configurable: true,
    value: true,
    writable: true,
  });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("admin skeletons, empty state, and network banner", () => {
  it("renders accessible admin skeleton components", () => {
    render(
      <div>
        <StatGridSkeleton count={4} />
        <ListSkeleton count={3} />
        <TableSkeleton rows={4} />
        <PanelGridSkeleton count={2} />
      </div>,
    );

    expect(screen.getByLabelText("Loading summary statistics")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByLabelText("Loading items")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByLabelText("Loading table rows")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByLabelText("Loading panels")).toHaveAttribute("aria-busy", "true");
  });

  it("renders EmptyState with title, body, and action", () => {
    render(
      <EmptyState
        title="No matching workspaces"
        body="Adjust filters to broaden results."
        action={<button type="button">Reset Filters</button>}
      />,
    );

    expect(screen.getByText("No matching workspaces")).toBeInTheDocument();
    expect(screen.getByText("Adjust filters to broaden results.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reset Filters" })).toBeInTheDocument();
  });

  it("reacts to browser offline and online events in NetworkBanner", () => {
    vi.useFakeTimers();
    render(<NetworkBanner />);

    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    act(() => {
      window.dispatchEvent(new Event("offline"));
    });
    expect(screen.getByRole("status")).toHaveTextContent(/you are offline/i);

    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    expect(screen.getByRole("status")).toHaveTextContent(/back online/i);

    act(() => {
      vi.advanceTimersByTime(3600);
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
