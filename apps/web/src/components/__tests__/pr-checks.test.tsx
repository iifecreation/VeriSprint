import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";

const mocks = vi.hoisted(() => ({ listRepoPrChecks: vi.fn() }));
vi.mock("@/lib/api", async (orig) => {
  const actual = await orig<typeof import("@/lib/api")>();
  return { apiErrorDetail: actual.apiErrorDetail, api: { listRepoPrChecks: (...a: unknown[]) => mocks.listRepoPrChecks(...a) } };
});

import { PrChecksPanel } from "@/components/PrChecksPanel";

const base = {
  repo_full_name: "acme/shop", pr_number: 7, requires_human_approval: true, publish_status: "not_published",
  publish_detail: "GitHub App credentials aren't configured on this server; the result is recorded in VeriSprint only.",
  created_at: "2026-12-11T10:00:00Z",
};

describe("PrChecksPanel (A10)", () => {
  it("marks results for an older head as stale and names the new head", async () => {
    mocks.listRepoPrChecks.mockResolvedValue([
      { ...base, id: "2", head_sha: "b".repeat(40), passed: true, summary: "All claims verified.", status: "current",
        superseded_by_sha: null, stale_reason: null },
      { ...base, id: "1", head_sha: "a".repeat(40), passed: true, summary: "Old pass.", status: "stale",
        superseded_by_sha: "b".repeat(40), stale_reason: "New commits pushed to the PR" },
    ]);
    render(<PrChecksPanel repoId="r1" />);
    expect(await screen.findByText("Stale")).toBeTruthy();
    expect(screen.getByText("Current")).toBeTruthy();
    expect(screen.getByText(/New commits pushed to the PR/).textContent).toContain(`Now at ${"b".repeat(12)}`);
    expect(screen.getAllByText(/recorded in VeriSprint only/)).toHaveLength(2); // never claims GitHub publishing
  });
});
