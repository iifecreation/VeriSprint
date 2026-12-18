import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import AssurancePage from "@/app/(app)/assurance/page";

const mockListProjects = vi.fn();
const mockGetProject = vi.fn();
const mockVerifyProject = vi.fn();
const mockAuditProject = vi.fn();
const mockRuntimeAudit = vi.fn();
const mockPublishReport = vi.fn();
const mockImportTickets = vi.fn();
const mockMilestoneDecision = vi.fn();
let mockRole: string | null = "reviewer";

vi.mock("@/lib/auth", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/auth")>();
  return {
    ...actual,
    useAccessTokenClaims: () => (mockRole ? { role: mockRole, workspace_id: "ws-1", sub: "u-1" } : null),
  };
});

vi.mock("@/components/RepoPicker", () => ({
  RepoPicker: ({ onChange }: { onChange: (id: string) => void }) => {
    return (
      <button type="button" onClick={() => onChange("repo-1")}>
        Select Repo
      </button>
    );
  },
}));

vi.mock("@/lib/api", async (orig) => ({
  apiErrorDetail: (await orig<typeof import("@/lib/api")>()).apiErrorDetail,
  api: {
    listAssuranceProjects: (...args: unknown[]) => mockListProjects(...args),
    getAssuranceProject: (...args: unknown[]) => mockGetProject(...args),
    verifyAssuranceProject: (...args: unknown[]) => mockVerifyProject(...args),
    auditAssuranceProject: (...args: unknown[]) => mockAuditProject(...args),
    runRuntimeAudit: (...args: unknown[]) => mockRuntimeAudit(...args),
    publishAssuranceReport: (...args: unknown[]) => mockPublishReport(...args),
    importProjectTickets: (...args: unknown[]) => mockImportTickets(...args),
    recordMilestoneDecision: (...args: unknown[]) => mockMilestoneDecision(...args),
  },
}));

const SAMPLE_PROJECT = {
  id: "proj-1",
  workspace_id: "ws-1",
  repo_id: "repo-1",
  name: "Launch Readiness Audit",
  description: null,
  spec_markdown: "- User registration\n- Stripe refunds",
  staging_url: "https://staging.example.com",
  last_audited_at: "2026-12-10T10:10:00Z",
  last_runtime_audited_at: null,
  readiness_status: "not_ready",
  finding_counts: {
    total: 2,
    critical: 1,
    high: 1,
    medium: 0,
    low: 0,
  },
  created_at: "2026-12-10T10:00:00Z",
  updated_at: "2026-12-10T10:00:00Z",
  coverage: {
    total: 2,
    verified: 1,
    partial: 0,
    missing: 1,
    unverifiable: 0,
    pending: 0,
    coverage_pct: 50,
  },
  requirements: [
    {
      id: "req-1",
      project_id: "proj-1",
      key: "REQ-1",
      title: "User registration",
      description: "Email and password signup",
      category: "auth",
      priority: "must",
      source_ref: "SPEC",
      created_at: "2026-12-10T10:00:00Z",
      updated_at: "2026-12-10T10:00:00Z",
      latest_verification: {
        id: "ver-1",
        requirement_id: "req-1",
        status: "verified",
        confidence_band: "high",
        score: 88,
        method: "static_evidence",
        rationale: "Static evidence check matched 2 commits and test files.",
        evidence_item_ids: ["e-1"],
        matched_files: ["app/routers/auth.py", "tests/test_auth.py"],
        gaps: [],
        verified_at: "2026-12-10T10:05:00Z",
      },
    },
    {
      id: "req-2",
      project_id: "proj-1",
      key: "REQ-2",
      title: "Automated Stripe refunds",
      description: "Handle refund webhooks",
      category: "billing",
      priority: "must",
      source_ref: "SPEC",
      created_at: "2026-12-10T10:00:00Z",
      updated_at: "2026-12-10T10:00:00Z",
      latest_verification: {
        id: "ver-2",
        requirement_id: "req-2",
        status: "missing",
        confidence_band: "high",
        score: 0,
        method: "static_evidence",
        rationale: "No repository commits or evidence items matched this requirement.",
        evidence_item_ids: [],
        matched_files: [],
        gaps: ["No matching implementation commits or code evidence found in the indexed repository."],
        verified_at: "2026-12-10T10:05:00Z",
      },
    },
  ],
  findings: [
    {
      id: "find-1",
      project_id: "proj-1",
      repo_id: "repo-1",
      severity: "critical",
      category: "security_secret",
      title: "Live Stripe secret key committed in source",
      description: "Added line in commit abc1234 matched a live stripe secret key pattern.",
      file_path: "app/payments.py",
      evidence_ref: "abc1234",
      method: "static_scan",
      recommendation: "Rotate the exposed credential immediately and load it from environment variables.",
      detected_at: "2026-12-10T10:10:00Z",
    },
    {
      id: "find-2",
      project_id: "proj-1",
      repo_id: "repo-1",
      severity: "high",
      category: "placeholder_mock",
      title: "Unimplemented stub (NotImplementedError)",
      description: "Added line in commit abc1234 indicates placeholder or unimplemented production logic.",
      file_path: "app/refunds.py",
      evidence_ref: "abc1234",
      method: "static_scan",
      recommendation: "Replace placeholder/stub code with real implementation and add an integration test.",
      detected_at: "2026-12-10T10:10:00Z",
    },
  ],
};

describe("AssurancePage", () => {
  beforeEach(() => {
    mockListProjects.mockReset();
    mockGetProject.mockReset();
    mockVerifyProject.mockReset();
    mockAuditProject.mockReset();
    mockRuntimeAudit.mockReset();
    mockPublishReport.mockReset();
    mockImportTickets.mockReset();
    mockMilestoneDecision.mockReset();
  });

  it("renders coverage breakdown, filters by status, and expands detected gaps", async () => {
    mockListProjects.mockResolvedValue([SAMPLE_PROJECT]);
    mockGetProject.mockResolvedValue(SAMPLE_PROJECT);

    render(<AssurancePage />);

    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));

    await waitFor(() => expect(screen.getByText("Launch Readiness Audit")).toBeInTheDocument());
    expect(screen.getByText("User registration")).toBeInTheDocument();
    expect(screen.getByText("Automated Stripe refunds")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Missing (1)" }));
    expect(screen.queryByText("User registration")).not.toBeInTheDocument();
    expect(screen.getByText("Automated Stripe refunds")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Toggle evidence for REQ-2" }));
    expect(
      screen.getByText(/No matching implementation commits or code evidence found/),
    ).toBeInTheDocument();
  });

  it("renders static application audit findings, filters by severity, and triggers re-scan", async () => {
    mockListProjects.mockResolvedValue([SAMPLE_PROJECT]);
    mockGetProject.mockResolvedValue(SAMPLE_PROJECT);
    mockAuditProject.mockResolvedValue(SAMPLE_PROJECT);

    render(<AssurancePage />);

    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));

    await waitFor(() => expect(screen.getByText("Static Application Audit")).toBeInTheDocument());
    expect(screen.getByText("Not Ready")).toBeInTheDocument();
    expect(screen.getByText("Live Stripe secret key committed in source")).toBeInTheDocument();
    expect(screen.getByText("app/payments.py")).toBeInTheDocument();
    expect(screen.getByText(/Rotate the exposed credential immediately/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Critical (1)" }));
    expect(screen.getByText("Live Stripe secret key committed in source")).toBeInTheDocument();
    expect(screen.queryByText("Unimplemented stub (NotImplementedError)")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Run Static Audit" }));
    await waitFor(() => expect(mockAuditProject).toHaveBeenCalledWith("proj-1"));
  });

  it("requires explicit non-production confirmation before running runtime staging probes", async () => {
    mockListProjects.mockResolvedValue([SAMPLE_PROJECT]);
    mockGetProject.mockResolvedValue(SAMPLE_PROJECT);
    mockRuntimeAudit.mockResolvedValue({
      ...SAMPLE_PROJECT,
      last_runtime_audited_at: "2026-12-10T10:15:00Z",
    });

    render(<AssurancePage />);

    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    await waitFor(() => expect(screen.getByText("Opt-in Runtime Staging Probe (Sandboxed)")).toBeInTheDocument());

    const probeBtn = screen.getByRole("button", { name: "Run Runtime Probe" });
    expect(probeBtn).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Optional routes to probe"), {
      target: { value: "/login, /pricing" },
    });
    fireEvent.click(
      screen.getByLabelText("I confirm this is a non-production staging URL safe for read-only HTTP probes."),
    );
    expect(probeBtn).not.toBeDisabled();

    fireEvent.click(probeBtn);
    await waitFor(() =>
      expect(mockRuntimeAudit).toHaveBeenCalledWith("proj-1", {
        staging_url: "https://staging.example.com",
        probe_paths: ["/login", "/pricing"],
        confirm_non_production: true,
      }),
    );
  });

  it("renders continuous regression alert banner when readiness drops between snapshots", async () => {
    const regressed = {
      ...SAMPLE_PROJECT,
      latest_regression: {
        has_previous_snapshot: true,
        has_regression: true,
        readiness_regressed: true,
        previous_readiness: "ready_static_only",
        current_readiness: "not_ready",
        coverage_delta_pct: -25,
        regressed_requirements: [{ key: "REQ-1", previous_status: "verified", current_status: "partial" }],
        improved_requirements: [],
        new_findings: ["critical:security_secret:app/payments.py:Live Stripe secret key committed in source"],
        resolved_findings: [],
        summary: "Regression detected: readiness dropped from ready_static_only to not_ready; 1 requirement(s) regressed (REQ-1).",
      },
    };
    mockListProjects.mockResolvedValue([regressed]);
    mockGetProject.mockResolvedValue(regressed);

    render(<AssurancePage />);

    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    await waitFor(() => expect(screen.getByText("Continuous Assurance Regression Detected")).toBeInTheDocument());
    expect(screen.getByText(/readiness dropped from ready_static_only to not_ready/)).toBeInTheDocument();
  });

  it("publishes a shareable client assurance report with portal and print link", async () => {
    mockListProjects.mockResolvedValue([SAMPLE_PROJECT]);
    mockGetProject.mockResolvedValue(SAMPLE_PROJECT);
    mockPublishReport.mockResolvedValue({
      report_id: "rep-1",
      share_token: "tok-abc123",
      portal_path: "/portal/tok-abc123",
      title: "Launch Readiness Audit — Software Delivery Assurance Report",
      summary_markdown: "## Executive Assurance Summary",
      readiness_status: "not_ready",
      coverage_pct: 50,
      expires_at: "2027-01-09T10:00:00Z",
      created_at: "2026-12-10T10:00:00Z",
    });

    render(<AssurancePage />);

    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    await waitFor(() => expect(screen.getByText("Launch Readiness Audit")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole("button", { name: "Publish Client Report" })).not.toBeDisabled());

    fireEvent.click(screen.getByRole("button", { name: "Publish Client Report" }));
    await waitFor(() => expect(mockPublishReport).toHaveBeenCalledWith("proj-1", 30));
    expect(screen.getByText("Shareable Client Assurance Report Published")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open / Print PDF" })).toHaveAttribute("href", "/portal/tok-abc123");
  });

  it("imports synced Jira/Linear tickets into a draft for review (A01)", async () => {
    mockListProjects.mockResolvedValue([SAMPLE_PROJECT]);
    mockGetProject.mockResolvedValue(SAMPLE_PROJECT);
    mockImportTickets.mockResolvedValue({
      imported_count: 2,
      skipped_count: 0,
      project: SAMPLE_PROJECT,
    });

    render(<AssurancePage />);

    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    await waitFor(() => expect(screen.getByText("Launch Readiness Audit")).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "Import Jira / Linear Tickets" }));
    await waitFor(() => expect(mockImportTickets).toHaveBeenCalledWith("proj-1"));
    expect(screen.getByText(/Added 2 Jira\/Linear ticket\(s\) to a draft requirements version\. Review and confirm it/)).toBeInTheDocument();
  });

  it("renders 12-dimension scorecard and records human contractor milestone sign-off", async () => {
    const projectWithMilestone = {
      ...SAMPLE_PROJECT,
      contractor_name: "Acme Dev Studio",
      milestone_amount_usd: 1500,
      contract_value_usd: 5000,
      approval_status: "pending_review",
      audit_dimensions: [
        {
          key: "security_vulnerabilities",
          label: "Security Vulnerabilities & Secrets",
          status: "fail",
          findings_count: 1,
          method: "static_scan",
          summary: "1 issue(s) flagged.",
        },
      ],
    };
    mockListProjects.mockResolvedValue([projectWithMilestone]);
    mockGetProject.mockResolvedValue(projectWithMilestone);
    mockMilestoneDecision.mockResolvedValue({
      ...projectWithMilestone,
      approval_status: "changes_requested",
      approved_by_email: "founder@example.com",
    });

    render(<AssurancePage />);

    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    await waitFor(() => expect(screen.getByText("12-Dimension Application Audit Scorecard")).toBeInTheDocument());
    expect(screen.getByText("Security Vulnerabilities & Secrets")).toBeInTheDocument();
    expect(screen.getByText("Acme Dev Studio")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Milestone review notes"), {
      target: { value: "Hold $1,500 until Stripe refunds pass tests." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Request Changes" }));
    await waitFor(() =>
      expect(mockMilestoneDecision).toHaveBeenCalledWith("proj-1", {
        decision: "changes_requested",
        notes: "Hold $1,500 until Stripe refunds pass tests.",
        override_blockers: false,
      }),
    );
  });

  it("shows viewers a read-only note instead of the add-requirement form (A07)", async () => {
    mockRole = "viewer";
    mockListProjects.mockResolvedValue([SAMPLE_PROJECT]);
    mockGetProject.mockResolvedValue(SAMPLE_PROJECT);
    render(<AssurancePage />);
    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    expect(await screen.findByText(/You have read-only access/)).toBeInTheDocument();
    expect(screen.queryByPlaceholderText("Add requirement title…")).toBeNull();
    mockRole = "reviewer";
  });

  it("tells the user when the last run stopped for budget (A18)", async () => {
    const project = {
      ...SAMPLE_PROJECT,
      latest_run: {
        id: "run-1", project_id: "proj-1", run_type: "requirement_verify", duration_ms: 3000, probes_executed: 0,
        estimated_cost_usd: 0.006, status: "stopped_budget", items_planned: 4, items_completed: 1,
        stop_reason: "Monthly compute budget reached during the run. Not checked: REQ-2, REQ-3, REQ-4.",
        created_at: "2026-12-11T10:00:00Z",
      },
    };
    mockListProjects.mockResolvedValue([project]);
    mockGetProject.mockResolvedValue(project);
    render(<AssurancePage />);
    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    expect(await screen.findByText(/Last run stopped early: monthly budget reached \(1 of 4 checks done\)/)).toBeInTheDocument();
    expect(screen.getByText(/Not checked: REQ-2, REQ-3, REQ-4/)).toBeInTheDocument();
  });

  it("shows contradicted requirements with their own badge and filter (ADR-0002)", async () => {
    const [verified, missing] = SAMPLE_PROJECT.requirements;
    const project = {
      ...SAMPLE_PROJECT,
      coverage: { ...SAMPLE_PROJECT.coverage, missing: 0, contradicted: 1 },
      requirements: [
        verified,
        { ...missing, latest_verification: { ...missing.latest_verification, status: "contradicted",
          gaps: ["Placeholder, TODO, or dead-code signal detected in matched evidence."] } },
      ],
    };
    mockListProjects.mockResolvedValue([project]);
    mockGetProject.mockResolvedValue(project);
    render(<AssurancePage />);
    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    const tab = await screen.findByRole("button", { name: "Contradicted (1)" });
    expect(screen.getByText("Contradicted")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Inconclusive \(/ })).not.toBeInTheDocument();
    fireEvent.click(tab);
    expect(screen.getByText("Automated Stripe refunds")).toBeInTheDocument();
    expect(screen.queryByText("User registration")).not.toBeInTheDocument();
  });

  it("shows each evidence level distinctly and never as equivalent (ADR-0008)", async () => {
    const [verified, missing] = SAMPLE_PROJECT.requirements;
    const v3 = (level: string, extra: object = {}) => ({
      ...verified.latest_verification,
      method: "evidence_v3",
      engine_version: "3.0.0-alpha.1",
      evidence_level: level,
      ...extra,
    });
    const project = {
      ...SAMPLE_PROJECT,
      requirements: [
        { ...verified, latest_verification: v3("executed_test", {
          criteria_evidence: [{ index: 0, text: "Login rejects a wrong password", status: "satisfied",
            evidence_level: "executed_test", relevance: "relevant", mandatory: true }],
        }) },
        { ...missing, key: "REQ-3", id: "req-3", latest_verification: { ...v3("static", { repository_view: "partial" }), requirement_id: "req-3" } },
        { ...missing, key: "REQ-4", id: "req-4", title: "Legacy row" },
        { ...missing, key: "REQ-5", id: "req-5", title: "Needs a person", latest_verification: {
          ...missing.latest_verification, engine_version: "3.0.0-alpha.1", status: "inconclusive",
          evidence_level: "none", needs_human_review: true, review_reasons: ["Route wiring could not be seen."] } },
      ],
    };
    mockListProjects.mockResolvedValue([project]);
    mockGetProject.mockResolvedValue(project);
    render(<AssurancePage />);
    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    expect(await screen.findByTestId("evidence-level-REQ-1")).toHaveTextContent("Executed test");
    expect(screen.getByTestId("evidence-level-REQ-3")).toHaveTextContent("Static code only");
    expect(screen.getByTestId("evidence-level-REQ-4")).toHaveTextContent("Evidence not graded");
    expect(screen.getByTestId("evidence-level-REQ-5")).toHaveTextContent("No qualifying evidence");
    expect(screen.getByText("Human review required")).toBeInTheDocument();
    // The status itself says what a "verified" rests on; code is never shown as observed behaviour.
    expect(screen.getByText("Verified (test executed)")).toBeInTheDocument();
    expect(screen.getByText("Verified (implementation only)")).toBeInTheDocument();
    expect(screen.queryByText("Verified (behaviour observed)")).not.toBeInTheDocument();
    expect(screen.getAllByText("Partial repository view")).toHaveLength(1);

    fireEvent.click(screen.getByRole("button", { name: "Toggle evidence for REQ-1" }));
    expect(screen.getByText("Evidence by criterion")).toBeInTheDocument();
    expect(screen.getByText("Login rejects a wrong password")).toBeInTheDocument();
    expect(screen.getByText(/satisfied · cited lines address it/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Toggle evidence for REQ-5" }));
    expect(screen.getByText(/Route wiring could not be seen\./)).toBeInTheDocument();
  });

  it("requires an explicit override and a reason to approve a not-ready delivery (A16)", async () => {
    const project = { ...SAMPLE_PROJECT, contractor_name: "Acme Dev Studio", approval_status: "pending_review" };
    mockListProjects.mockResolvedValue([project]);
    mockGetProject.mockResolvedValue(project);
    mockMilestoneDecision.mockResolvedValue({ ...project, approval_status: "approved" });
    render(<AssurancePage />);
    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    const approve = (await screen.findByRole("button", { name: "Approve Milestone" })) as HTMLButtonElement;
    expect(screen.getByText("Readiness is Not Ready")).toBeInTheDocument();
    expect(approve.disabled).toBe(true);

    fireEvent.click(screen.getByLabelText(/Approve anyway/));
    fireEvent.change(screen.getByLabelText("Milestone review notes"), { target: { value: "too short" } });
    expect(approve.disabled).toBe(true);
    const reason = "Key revoked; client accepted the residual risk in writing.";
    fireEvent.change(screen.getByLabelText("Milestone review notes"), { target: { value: reason } });
    expect(approve.disabled).toBe(false);
    fireEvent.click(approve);
    await waitFor(() =>
      expect(mockMilestoneDecision).toHaveBeenCalledWith("proj-1", { decision: "approved", notes: reason, override_blockers: true }),
    );
  });

  it("hides milestone decision controls from roles that cannot decide", async () => {
    mockRole = "developer";
    const projectWithMilestone = { ...SAMPLE_PROJECT, contractor_name: "Acme Dev Studio", approval_status: "pending_review" };
    mockListProjects.mockResolvedValue([projectWithMilestone]);
    mockGetProject.mockResolvedValue(projectWithMilestone);

    render(<AssurancePage />);
    fireEvent.click(screen.getByRole("button", { name: "Select Repo" }));
    await waitFor(() => expect(screen.getByText("Acme Dev Studio")).toBeInTheDocument());

    expect(screen.queryByRole("button", { name: "Approve Milestone" })).not.toBeInTheDocument();
    expect(screen.getByText(/Only reviewers, admins and owners can record a milestone decision/)).toBeInTheDocument();
    mockRole = "reviewer";
  });
});
