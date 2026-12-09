import { describe, it, expect, vi, afterEach, beforeEach } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { EmptyState, ErrorState, LoadingState } from "../ui";
import { PanelGridSkeleton, StatGridSkeleton, TableSkeleton, TicketListSkeleton } from "../Skeletons";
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

describe("web async states and skeletons", () => {
  it("renders ErrorState alert and triggers onRetry", () => {
    const onRetry = vi.fn();
    render(<ErrorState title="API offline" message="Request timed out" onRetry={onRetry} />);

    expect(screen.getByRole("alert")).toHaveTextContent("API offline");
    expect(screen.getByRole("alert")).toHaveTextContent("Request timed out");

    fireEvent.click(screen.getByRole("button", { name: /retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("renders EmptyState with body and optional CTA action", () => {
    render(
      <EmptyState
        title="No tickets found"
        body="Connect a repo to start tracking."
        action={<button type="button">Connect Repo</button>}
      />,
    );

    expect(screen.getByText("No tickets found")).toBeInTheDocument();
    expect(screen.getByText("Connect a repo to start tracking.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Connect Repo" })).toBeInTheDocument();
  });

  it("renders accessible skeleton loaders and LoadingState pill", () => {
    render(
      <div>
        <StatGridSkeleton count={3} />
        <TicketListSkeleton count={2} />
        <PanelGridSkeleton count={2} />
        <TableSkeleton rows={3} />
        <LoadingState label="Syncing…" />
      </div>,
    );

    expect(screen.getByLabelText("Loading summary metrics")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByLabelText("Loading tickets")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByLabelText("Loading analytics panels")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByLabelText("Loading table rows")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByText("Syncing…")).toBeInTheDocument();
  });

  it("shows NetworkBanner on offline and reconnected events", async () => {
    vi.useFakeTimers();
    render(<NetworkBanner />);

    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    act(() => {
      window.dispatchEvent(new Event("offline"));
    });
    expect(screen.getByRole("status")).toHaveTextContent(/appear to be offline/i);

    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    expect(screen.getByRole("status")).toHaveTextContent(/back online/i);

    await act(async () => {
      vi.advanceTimersByTime(3600);
    });
    await act(async () => {
      vi.advanceTimersByTime(500);
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
