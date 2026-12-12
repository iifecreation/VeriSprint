import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { MilestoneDetail } from "@/lib/api";

const mocks = vi.hoisted(() => ({
  listMilestones: vi.fn(),
  getMilestone: vi.fn(),
  submitMilestoneDelivery: vi.fn(),
  decideMilestone: vi.fn(),
  clientListMilestones: vi.fn(),
  clientGetMilestone: vi.fn(),
}));
vi.mock("@/lib/api", async (orig) => {
  const actual = await orig<typeof import("@/lib/api")>();
  const api = Object.fromEntries(Object.keys(mocks).map((k) => [k, (...a: unknown[]) => mocks[k as keyof typeof mocks](...a)]));
  return { apiErrorDetail: actual.apiErrorDetail, api };
});
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

import { MilestonesPanel } from "@/components/MilestonesPanel";
import ClientMilestonesPage from "@/app/client/page";

const SHA = "a".repeat(40);

function milestone(over: Partial<MilestoneDetail> = {}): MilestoneDetail {
  return {
    id: "m1", project_id: "p1", project_name: "Checkout", name: "Milestone 3", due_date: "2027-01-15",
    contract_ref: "SOW-12", baseline_version: 2, status: "submitted", created_at: "2026-12-11T10:00:00Z",
    latest_readiness: "not_ready", open_recheck_request: false, client_access: [],
    submissions: [{
      id: "s1", version: 1, delivery_ref: SHA, notes: null, submitted_by: "dev@example.com", created_at: "2026-12-11T10:00:00Z",
      checks: [{ id: "c1", attempt: 1, report_id: "r1", report_version: 4, input_hash: "h".repeat(64), readiness: "not_ready",
                 coverage_percent: 50, reason: null, created_at: "2026-12-11T10:00:00Z" }],
    }],
    events: [{ id: "e1", kind: "submitted", decision: null, body: "Submission 1", actor_label: "dev@example.com",
               actor_role: "developer", submission_id: "s1", check_id: null, created_at: "2026-12-11T10:00:00Z" }],
    ...over,
  };
}

async function openFirst(role: string, detail: MilestoneDetail) {
  mocks.listMilestones.mockResolvedValue([detail]);
  mocks.getMilestone.mockResolvedValue(detail);
  render(<MilestonesPanel projectId="p1" role={role} />);
  fireEvent.click(await screen.findByRole("button", { name: /Milestone 3/ }));
  await screen.findByRole("list", { name: "Submissions" });
}

describe("MilestonesPanel (VS-07)", () => {
  beforeEach(() => Object.values(mocks).forEach((m) => m.mockReset()));

  it("gives viewers the history but no forms", async () => {
    await openFirst("viewer", milestone());
    expect(screen.getByText("Check 1:", { exact: false })).toBeTruthy();
    expect(screen.queryByPlaceholderText("Milestone name…")).toBeNull();
    expect(screen.queryByRole("button", { name: "Record decision" })).toBeNull();
    expect(screen.queryByPlaceholderText("Add a comment…")).toBeNull();
  });

  it("makes a reviewer confirm an override before accepting a Not Ready delivery", async () => {
    mocks.decideMilestone.mockResolvedValue(milestone({ status: "accepted" }));
    await openFirst("reviewer", milestone());
    fireEvent.change(screen.getByLabelText("Decision"), { target: { value: "accepted" } });
    fireEvent.change(screen.getByLabelText("Reason for the decision"), { target: { value: "Client accepts the open risk in writing." } });
    const record = screen.getByRole("button", { name: "Record decision" }) as HTMLButtonElement;
    expect(record.disabled).toBe(true);
    fireEvent.click(screen.getByRole("checkbox", { name: /Accept anyway/ }));
    expect(record.disabled).toBe(false);
    fireEvent.click(record);
    await waitFor(() => expect(mocks.decideMilestone).toHaveBeenCalledWith("m1", {
      decision: "accepted", reason: "Client accepts the open risk in writing.", override_blockers: true }));
  });

  it("lets a developer submit a commit and shows the API's reason when it is refused", async () => {
    mocks.submitMilestoneDelivery.mockRejectedValueOnce(new Error(
      'API 422: {"detail":"That commit hasn\'t been ingested for this project\'s repository yet."}'));
    await openFirst("developer", milestone({ status: "changes_requested" }));
    expect(screen.queryByRole("button", { name: "Record decision" })).toBeNull();
    fireEvent.change(screen.getByPlaceholderText("Commit SHA (at least 7 characters)"), { target: { value: "abc1234" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit and check" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/hasn't been ingested/);
    expect(mocks.submitMilestoneDelivery).toHaveBeenCalledWith("m1", { delivery_ref: "abc1234", notes: "" });
  });
});

describe("Client milestones page (A14)", () => {
  beforeEach(() => Object.values(mocks).forEach((m) => m.mockReset()));

  it("shows shared milestones and explains when access has ended", async () => {
    mocks.clientListMilestones.mockResolvedValueOnce([milestone()]).mockResolvedValue([]);
    mocks.clientGetMilestone.mockRejectedValueOnce(new Error(
      'API 404: {"detail":"Milestone not found or your access has ended."}'));
    render(<ClientMilestonesPage />);
    fireEvent.click(await screen.findByRole("button", { name: /Milestone 3/ }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/your access has ended/);
    expect(await screen.findByText("Nothing shared with you yet")).toBeTruthy();
  });

  it("offers the redacted PDF for each check", async () => {
    mocks.clientListMilestones.mockResolvedValue([milestone()]);
    mocks.clientGetMilestone.mockResolvedValue(milestone());
    render(<ClientMilestonesPage />);
    fireEvent.click(await screen.findByRole("button", { name: /Milestone 3/ }));
    expect(await screen.findByRole("button", { name: "Download PDF" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Record decision" })).toBeNull();
  });
});
