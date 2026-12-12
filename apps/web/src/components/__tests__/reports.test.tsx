import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import ReportsPage from "@/app/(app)/reports/page";
import type { AssuranceReportSnapshot } from "@/lib/api";

const mocks = vi.hoisted(() => ({
  listAssuranceProjects: vi.fn(),
  listReportVersions: vi.fn(),
  createReportVersion: vi.fn(),
  getReport: vi.fn(),
  listReportShares: vi.fn(),
  createReportShare: vi.fn(),
  revokeReportShare: vi.fn(),
  exportReport: vi.fn(),
}));
const state = vi.hoisted(() => ({ role: "reviewer", flags: { legacy_reports: false } as Record<string, boolean> }));

vi.mock("@/lib/auth", async (orig) => ({
  ...(await orig<typeof import("@/lib/auth")>()),
  useAccessTokenClaims: () => ({ role: state.role, workspace_id: "ws-1", sub: "u-1" }),
}));
vi.mock("@/lib/moduleFlags", () => ({ useModuleFlags: () => state.flags }));
vi.mock("@/components/LegacyReports", () => ({ LegacyReports: () => <div>Legacy narrative reports</div> }));
vi.mock("@/components/RepoPicker", () => ({
  RepoPicker: ({ onChange }: { onChange: (id: string) => void }) => (
    <button type="button" onClick={() => onChange("repo-1")}>
      Select Repo
    </button>
  ),
}));
vi.mock("@/lib/api", async (orig) => {
  const actual = await orig<typeof import("@/lib/api")>();
  return {
    apiErrorDetail: actual.apiErrorDetail,
    api: Object.fromEntries(Object.keys(mocks).map((k) => [k, (...a: unknown[]) => mocks[k as keyof typeof mocks](...a)])),
  };
});

const snapshot: AssuranceReportSnapshot = {
  schema_version: 1,
  executive_summary: {
    readiness_status: "not_ready",
    readiness_label: "Not ready",
    coverage_pct: 33.3,
    requirements: { total: 3, verified: 1, partial: 0, missing: 1, unverifiable: 0, not_checked: 1 },
    findings: { critical: 0, high: 1, medium: 0, low: 0 },
    text: "1 of 3 requirements verified (33.3%).",
  },
  scope: {
    project: "Checkout M2", milestone: "M2", contractor: "Acme Agency", contract_value_usd: null, milestone_amount_usd: 1500,
    repository: "acme/checkout", staging_url: null, static_audit_at: "2026-12-01T00:00:00+00:00", runtime_audit_at: null,
  },
  requirements: [
    { key: "REQ-1", title: "Card payments", priority: "must", category: "general", status: "verified", status_label: "Verified",
      confidence: "high", score: 90, rationale: "Charge flow implemented.", gaps: [], matched_files: ["app/pay/charge.py"], checked_at: null },
  ],
  audit_dimensions: [],
  findings: {
    critical: [], medium: [], low: [],
    high: [{ title: "Hard-coded API key", category: "security_secret", description: "A key is committed.", file_path: "app/pay/keys.py",
      evidence_ref: null, method: "static_scan", recommendation: "Rotate it." }],
  },
  unverified_areas: ["No runtime check against a running build has run, so behaviour in use is untested."],
  remediation: [{ priority: "high", item: "Hard-coded API key", action: "Rotate it." }],
  sign_off: { status: "changes_requested", notes: null, approved_by: "rev@example.com", approved_at: "2026-12-02T00:00:00+00:00",
    history: [{ decision: "changes_requested", by: "rev@example.com", at: "2026-12-02T00:00:00+00:00", notes: "Refunds missing." }] },
};
const version = { id: "rep-2", project_id: "p1", version: 2, title: "Checkout M2: Delivery Assurance Report", input_hash: "a".repeat(64),
  readiness_status: "not_ready", readiness_label: "Not ready", coverage_pct: 33.3, findings: { high: 1 }, created_at: "2026-12-10T10:00:00+00:00" };

async function openReport() {
  render(<ReportsPage />);
  fireEvent.click(screen.getByText("Select Repo"));
  await screen.findByRole("region", { name: "Executive summary" });
}

describe("Reports page", () => {
  beforeEach(() => {
    Object.values(mocks).forEach((m) => m.mockReset());
    state.role = "reviewer";
    state.flags = { legacy_reports: false };
    mocks.listAssuranceProjects.mockResolvedValue([{ id: "p1", name: "Checkout M2" }]);
    mocks.listReportVersions.mockResolvedValue([version]);
    mocks.getReport.mockResolvedValue({ id: "rep-2", snapshot_json: snapshot });
    mocks.listReportShares.mockResolvedValue([]);
  });

  it("renders every section of the selected version from its snapshot", async () => {
    await openReport();
    expect(screen.getByText("1 of 3 requirements verified (33.3%).")).toBeInTheDocument();
    for (const name of ["Scope", "Requirements", "Findings by severity", "Not verified", "Remediation", "Sign-off"]) {
      expect(screen.getByRole("region", { name })).toBeInTheDocument();
    }
    expect(within(screen.getByRole("region", { name: "Findings by severity" })).getByText("app/pay/keys.py")).toBeInTheDocument();
    expect(screen.getByText(/Input hash aaaaaaaaaaaaaaaa/)).toBeInTheDocument();
    expect(screen.queryByText("Legacy narrative reports")).not.toBeInTheDocument();
  });

  it("downloads exports and creates a version", async () => {
    const createObjectURL = vi.fn(() => "blob:x");
    Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    mocks.exportReport.mockResolvedValue({ blob: new Blob(["{}"]), filename: "checkout-v2.json" });
    await openReport();
    fireEvent.click(screen.getByRole("button", { name: "CSV" }));
    await waitFor(() => expect(mocks.exportReport).toHaveBeenCalledWith("rep-2", "csv"));
    await waitFor(() => expect(click).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "PDF" }));
    await waitFor(() => expect(mocks.exportReport).toHaveBeenCalledWith("rep-2", "pdf"));

    mocks.createReportVersion.mockResolvedValue({ ...version, id: "rep-3", version: 3 });
    mocks.listReportVersions.mockResolvedValue([{ ...version, id: "rep-3", version: 3 }, version]);
    fireEvent.click(screen.getByRole("button", { name: /Create report version/ }));
    await waitFor(() => expect(mocks.createReportVersion).toHaveBeenCalledWith("p1"));
    await waitFor(() => expect(mocks.getReport).toHaveBeenLastCalledWith("rep-3"));
    click.mockRestore();
  });

  it("lets reviewers create and revoke scoped share links", async () => {
    await openReport();
    const share = { id: "s1", scope: "summary", portal_path: "/portal/tok", expires_at: "2099-01-01T00:00:00+00:00",
      revoked: false, revoked_at: null, created_at: "2026-12-10T10:00:00+00:00" };
    mocks.createReportShare.mockResolvedValue(share);
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "7" } });
    fireEvent.click(screen.getByRole("button", { name: "Create link" }));
    await waitFor(() => expect(mocks.createReportShare).toHaveBeenCalledWith("rep-2", "summary", 7));
    const links = within(screen.getByRole("list", { name: "Share links" }));
    expect(await links.findByText(/Active until/)).toBeInTheDocument();

    mocks.revokeReportShare.mockResolvedValue({ ...share, revoked: true, revoked_at: "2026-12-11T00:00:00+00:00" });
    fireEvent.click(links.getByRole("button", { name: "Revoke" }));
    expect(await links.findByText("Revoked")).toBeInTheDocument();
  });

  it("hides creation from viewers and sharing from developers; shows legacy reports only when enabled", async () => {
    state.role = "viewer";
    const { unmount } = render(<ReportsPage />);
    fireEvent.click(screen.getByText("Select Repo"));
    await screen.findByRole("region", { name: "Executive summary" });
    expect(screen.queryByRole("button", { name: /Create report version/ })).not.toBeInTheDocument();
    unmount();

    state.role = "developer";
    state.flags = { legacy_reports: true };
    await openReport();
    expect(screen.getByRole("button", { name: /Create report version/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Create link" })).not.toBeInTheDocument();
    expect(screen.getByText("Legacy narrative reports")).toBeInTheDocument();
  });
});
