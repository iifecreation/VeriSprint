import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import CalibrationPage from "@/app/(app)/accuracy/page";

const mockGetCalibration = vi.fn();

vi.mock("@/components/RepoPicker", () => ({
  RepoPicker: ({ onChange }: { onChange: (id: string) => void }) => (
    <button type="button" onClick={() => onChange("repo-1")}>
      Select Repo
    </button>
  ),
}));

vi.mock("@/lib/api", () => ({ api: { getCalibration: (...a: unknown[]) => mockGetCalibration(...a) } }));

const months = [
  { month: "2026-10", tickets_checked: 2, tickets_supported: 1, tickets_with_open_flags: 0, avg_confidence_score: 81, supported_pct: 50 },
  { month: "2026-11", tickets_checked: 3, tickets_supported: 2, tickets_with_open_flags: 1, avg_confidence_score: 91, supported_pct: 66.7 },
];

describe("Calibration page", () => {
  beforeEach(() => mockGetCalibration.mockReset());

  it("shows repository-level months, newest first, and never a person", async () => {
    mockGetCalibration.mockResolvedValue(months);
    render(<CalibrationPage />);
    fireEvent.click(screen.getByText("Select Repo"));

    expect(await screen.findByText("+16.7 pts")).toBeInTheDocument();
    expect(mockGetCalibration).toHaveBeenCalledWith("repo-1");
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("November 2026");
    expect(rows[0]).toHaveTextContent("66.7% (2/3)");
    expect(rows[1]).toHaveTextContent("October 2026");
    expect(screen.queryByText(/engineer|@\w+/i)).not.toBeInTheDocument();
  });

  it("says a trend needs two months instead of inventing one", async () => {
    mockGetCalibration.mockResolvedValue([months[0]]);
    render(<CalibrationPage />);
    fireEvent.click(screen.getByText("Select Repo"));
    expect(await screen.findByText("Needs at least two months of checks")).toBeInTheDocument();
  });

  it("has empty and error states", async () => {
    mockGetCalibration.mockResolvedValueOnce([]).mockRejectedValueOnce(new Error("down"));
    const { unmount } = render(<CalibrationPage />);
    fireEvent.click(screen.getByText("Select Repo"));
    expect(await screen.findByText("No calibration history yet")).toBeInTheDocument();
    unmount();
    render(<CalibrationPage />);
    fireEvent.click(screen.getByText("Select Repo"));
    expect(await screen.findByText("Couldn't load calibration")).toBeInTheDocument();
  });
});
