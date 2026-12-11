import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { DeliveryOverviewPanel } from "../DeliveryOverview";
import type { DeliveryOverview } from "@/lib/api";

const base: DeliveryOverview = {
  generated_at: "2026-12-11T10:00:00Z",
  claims: { claimed: 4, supported: 1, partial: 1, not_supported: 1, not_scored: 1 },
  requirements: { total: 3, verified: 1, partial: 0, missing: 1, unverifiable: 0, pending: 1 },
  projects: [
    {
      id: "p1", name: "Checkout", readiness_status: "not_ready",
      requirements: { total: 3, verified: 1, partial: 0, missing: 1, unverifiable: 0, pending: 1 },
      coverage_pct: 33.3, critical_findings: 1, high_findings: 0, last_audited_at: "2026-12-11T07:00:00Z",
      approval_status: "pending_review",
    },
    {
      id: "p2", name: "Docs site", readiness_status: "ready_static_only",
      requirements: { total: 0, verified: 0, partial: 0, missing: 0, unverifiable: 0, pending: 0 },
      coverage_pct: null, critical_findings: 0, high_findings: 0, last_audited_at: null, approval_status: "pending_review",
    },
  ],
  risks: [
    { kind: "audit", severity: "critical", title: "Checkout: not ready", detail: "1 critical and 0 high finding(s) open.", href: "/assurance?project=p1" },
    { kind: "claim", severity: "high", title: "OV-2 is marked done", detail: "Evidence doesn't support the claim (score 12).", href: "/dashboard?ticket=OV-2" },
  ],
  risk_total: 30,
  orphan_commits_30d: 1,
  open_flags: 2,
  freshness: { last_commit_at: "2026-12-10T10:00:00Z", last_claim_check_at: null, last_requirement_check_at: null, last_audit_at: null },
};

describe("DeliveryOverviewPanel", () => {
  it("lists risks most-severe first, each linking to where it can be acted on", () => {
    render(<DeliveryOverviewPanel overview={base} />);
    const items = within(screen.getByRole("list", { name: "Delivery risks" })).getAllByRole("link");
    expect(items[0]).toHaveAttribute("href", "/assurance?project=p1");
    expect(items[1]).toHaveAttribute("href", "/dashboard?ticket=OV-2");
    expect(screen.getByText("30 open items")).toBeInTheDocument();
    expect(screen.getByText("Showing the 2 most severe of 30.")).toBeInTheDocument();
  });

  it("uses neutral verdict labels and shows unknowns as unknown", () => {
    render(<DeliveryOverviewPanel overview={base} />);
    expect(screen.getByText("No blocking findings (static checks only)")).toBeInTheDocument();
    expect(screen.queryByText(/production ready|^ready$/i)).not.toBeInTheDocument();
    expect(screen.getByText("No requirements")).toBeInTheDocument(); // not "0%"
    expect(screen.getAllByText("Never").length).toBeGreaterThanOrEqual(3);
    expect(screen.getByRole("img", { name: /Evidence supports: 1, Partly supported: 1, Not supported: 1, Not checked yet: 1/ })).toBeInTheDocument();
  });

  it("explains empty states without inventing numbers", () => {
    render(
      <DeliveryOverviewPanel
        overview={{
          ...base,
          claims: { claimed: 0, supported: 0, partial: 0, not_supported: 0, not_scored: 0 },
          requirements: { total: 0, verified: 0, partial: 0, missing: 0, unverifiable: 0, pending: 0 },
          projects: [], risks: [], risk_total: 0, open_flags: 0,
        }}
      />,
    );
    expect(screen.getByText(/Nothing in the stored evidence needs attention/)).toBeInTheDocument();
    expect(screen.getByText("No ticket is marked done or in review yet.")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create one from a spec" })).toHaveAttribute("href", "/assurance");
  });

  it("hands links to its own claim list to the page instead of navigating", () => {
    const onSamePageLink = vi.fn();
    render(<DeliveryOverviewPanel overview={base} onSamePageLink={onSamePageLink} />);
    fireEvent.click(screen.getByText("OV-2 is marked done"));
    expect(onSamePageLink).toHaveBeenCalledTimes(1);
    expect(onSamePageLink.mock.calls[0][0].get("ticket")).toBe("OV-2");
    expect(window.location.search).toBe("?ticket=OV-2");
    fireEvent.click(screen.getByText("Checkout: not ready")); // another page: a normal link
    expect(onSamePageLink).toHaveBeenCalledTimes(1);
  });
});
