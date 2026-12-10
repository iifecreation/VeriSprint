import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import AssurancePage from "@/app/(app)/assurance/page";

const mockListProjects = vi.fn();
const mockGetProject = vi.fn();
const mockVerifyProject = vi.fn();

vi.mock("@/components/RepoPicker", () => ({
  RepoPicker: ({ onChange }: { onChange: (id: string) => void }) => {
    return (
      <button type="button" onClick={() => onChange("repo-1")}>
        Select Repo
      </button>
    );
  },
}));

vi.mock("@/lib/api", () => ({
  api: {
    listAssuranceProjects: (...args: unknown[]) => mockListProjects(...args),
    getAssuranceProject: (...args: unknown[]) => mockGetProject(...args),
    verifyAssuranceProject: (...args: unknown[]) => mockVerifyProject(...args),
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
};

describe("AssurancePage", () => {
  beforeEach(() => {
    mockListProjects.mockReset();
    mockGetProject.mockReset();
    mockVerifyProject.mockReset();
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
});
