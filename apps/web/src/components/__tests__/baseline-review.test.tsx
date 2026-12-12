import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { BaselineReview } from "@/components/BaselineReview";
import type { RequirementBaseline } from "@/lib/api";

const mocks = vi.hoisted(() => ({
  getBaseline: vi.fn(), updateBaselineRequirement: vi.fn(), removeBaselineRequirement: vi.fn(),
  confirmBaseline: vi.fn(), createBaseline: vi.fn(),
}));
vi.mock("@/lib/api", async (orig) => {
  const actual = await orig<typeof import("@/lib/api")>();
  return {
    apiErrorDetail: actual.apiErrorDetail,
    api: Object.fromEntries(Object.entries(mocks).map(([k, fn]) => [k, (...a: unknown[]) => fn(...a)])),
  };
});

const req = (key: string, title: string, ambiguities: string[] = [], criteria: string[] = ["It works"]) => ({
  key, title, description: title, category: "general", priority: "should", acceptance_criteria: criteria,
  source_excerpt: `- ${title}`, source_ref: "Checkout · L3", ambiguities, accepted_ambiguity: false,
  accepted_by: null, content_hash: "h",
});

const DRAFT: RequirementBaseline = {
  id: "b-1", version: 2, status: "draft", source_kind: "markdown", source_name: "prd.md",
  source_sha256: "a".repeat(64), requirement_count: 2, unresolved_count: 1, lock_version: 1,
  created_at: "2026-12-11T10:00:00Z", confirmed_at: null, source_text: "- Card payments\n- Checkout fast",
  requirements: [req("REQ-1", "Card payments"), req("REQ-2", "Checkout should be fast", ["Vague wording ('fast'): state a measurable target."], [])],
};
const SUMMARIES = [
  { ...DRAFT },
  { ...DRAFT, id: "b-0", version: 1, status: "confirmed" as const, lock_version: 3 },
];

function renderReview(over: Partial<React.ComponentProps<typeof BaselineReview>> = {}) {
  const onChanged = vi.fn();
  render(<BaselineReview projectId="p-1" baselines={SUMMARIES} canConfirm readOnly={false} onChanged={onChanged} {...over} />);
  return onChanged;
}

describe("BaselineReview", () => {
  beforeEach(() => {
    Object.values(mocks).forEach((m) => m.mockReset());
    mocks.getBaseline.mockResolvedValue(DRAFT);
  });

  it("shows candidates with excerpts and flags, and gates confirmation on ambiguity", async () => {
    const onChanged = renderReview();
    expect(await screen.findByText("Card payments")).toBeTruthy();
    expect(screen.getByText(/Vague wording/)).toBeTruthy();
    expect(screen.getAllByText("Source excerpt")).toHaveLength(2);
    const confirm = screen.getByRole("button", { name: "Confirm version 2" }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    expect(screen.getByText(/1 flagged requirement still needs an edit/)).toBeTruthy();

    fireEvent.click(screen.getByLabelText("Accept REQ-2 as written"));
    expect(confirm.disabled).toBe(false);
    mocks.confirmBaseline.mockResolvedValue({
      baseline: { ...DRAFT, status: "confirmed" }, added: ["REQ-2"], changed: ["REQ-1"], unchanged: [], retired: ["REQ-3"],
    });
    fireEvent.click(confirm);
    await waitFor(() => expect(mocks.confirmBaseline).toHaveBeenCalledWith("b-1", 1, ["REQ-2"]));
    expect(await screen.findByText(/Version 2 confirmed: 1 added, 1 changed/)).toBeTruthy();
    expect(screen.getByText(/earlier results for these no longer apply/)).toBeTruthy();
    expect(onChanged).toHaveBeenCalled();
  });

  it("marks ticket-import drafts: new tickets vs requirements already live", async () => {
    const ticketDraft = {
      ...DRAFT, source_kind: "tickets", source_name: "Jira/Linear import (1 ticket(s))",
      requirements: [{ ...req("REQ-1", "Card payments"), carried_over: true },
                     { ...req("REQ-4", "Payout report"), source_ref: "TICKET:PAY-7" }],
    };
    mocks.getBaseline.mockResolvedValue(ticketDraft);
    renderReview({ baselines: [ticketDraft] });
    expect(await screen.findByText("Payout report")).toBeTruthy();
    expect(screen.getAllByText("Jira/Linear import (1 ticket(s))").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Unchanged, already live")).toHaveLength(1);
    expect(screen.getAllByText("New from ticket")).toHaveLength(1);
  });

  it("edits a candidate with the current lock version and shows conflicts", async () => {
    renderReview();
    await screen.findByText("Checkout should be fast");
    fireEvent.click(screen.getByLabelText("Edit REQ-2"));
    fireEvent.change(screen.getByLabelText("Acceptance criteria, one per line"), { target: { value: "p95 under 3s\n\n" } });
    mocks.updateBaselineRequirement.mockRejectedValueOnce(
      new Error('API x failed: 409 {"detail":"This baseline changed since you loaded it. Reload and try again."}'));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", "This baseline changed since you loaded it. Reload and try again.");
    expect(mocks.updateBaselineRequirement).toHaveBeenCalledWith("b-1", "REQ-2", 1, {
      title: "Checkout should be fast", description: "Checkout should be fast", acceptance_criteria: ["p95 under 3s"] });
  });

  it("lets developers edit but not confirm, and viewers only read", async () => {
    renderReview({ canConfirm: false });
    await screen.findByText("Card payments");
    expect(screen.queryByRole("button", { name: /Confirm version/ })).toBeNull();
    expect(screen.queryByLabelText("Accept REQ-2 as written")).toBeNull();
    expect(screen.getByText(/A reviewer or workspace admin must confirm/)).toBeTruthy();
    expect(screen.getByLabelText("Edit REQ-1")).toBeTruthy();
  });

  it("hides editing controls for viewers", async () => {
    renderReview({ canConfirm: false, readOnly: true });
    await screen.findByText("Card payments");
    expect(screen.queryByLabelText("Edit REQ-1")).toBeNull();
    expect(screen.queryByRole("button", { name: /New version/ })).toBeNull();
  });

  it("uploads a new version from pasted text", async () => {
    mocks.createBaseline.mockResolvedValue(DRAFT);
    const onChanged = renderReview({ baselines: [] });
    expect(screen.getByText(/No baseline yet/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /New version/ }));
    fireEvent.change(screen.getByLabelText("Requirements source"), { target: { value: "- Refunds" } });
    fireEvent.change(screen.getByLabelText("Source name"), { target: { value: "prd.md" } });
    fireEvent.click(screen.getByRole("button", { name: "Extract draft" }));
    await waitFor(() => expect(mocks.createBaseline).toHaveBeenCalledWith("p-1", "- Refunds", "prd.md"));
    expect(onChanged).toHaveBeenCalled();
  });
});
