import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import OnboardingPage from "@/app/(app)/onboarding/page";
import type { Onboarding } from "@/lib/api";

const mocks = vi.hoisted(() => ({
  getOnboarding: vi.fn(),
  setOnboardingUseCase: vi.fn(),
  selectOnboardingRepos: vi.fn(),
  confirmOnboardingImport: vi.fn(),
  retryOnboardingImport: vi.fn(),
}));
let mockRole = "owner";

vi.mock("@/lib/auth", async (orig) => ({
  ...(await orig<typeof import("@/lib/auth")>()),
  useAccessTokenClaims: () => ({ role: mockRole, workspace_id: "ws-1", sub: "u-1" }),
}));
vi.mock("@/lib/api", async (orig) => {
  const actual = await orig<typeof import("@/lib/api")>();
  return {
    apiErrorDetail: actual.apiErrorDetail,
    api: Object.fromEntries(Object.keys(mocks).map((k) => [k, (...a: unknown[]) => mocks[k as keyof typeof mocks](...a)])),
  };
});

const step = (key: string, status: string, label = key) => ({ key, label, status, detail: `${key} detail`, href: null });

function state(over: Partial<Onboarding> = {}): Onboarding {
  return {
    use_case: null,
    use_cases: { verify_claims: "Check that work marked done is really done", audit_requirements: "Audit a delivery" },
    steps: [step("use_case", "todo"), step("github", "done"), step("repos", "todo"), step("budget", "todo"), step("import", "blocked")] as Onboarding["steps"],
    repos: [
      { id: "r1", full_name: "org/one", selected: true, in_plan: true, import_status: "not_started", import_error: null, import_finished_at: null, commit_count: 0, import_done: 0, import_total: null },
      { id: "r2", full_name: "org/two", selected: true, in_plan: false, import_status: "not_started", import_error: null, import_finished_at: null, commit_count: 0, import_done: 0, import_total: null },
    ],
    budget: { plan_tier: "free", max_repos: 1, selected_count: 2, history_days: 30, max_commits_per_repo: 100, confirmed_at: null },
    completed: 1,
    total: 5,
    complete: false,
    ...over,
  };
}

describe("Setup page", () => {
  beforeEach(() => {
    Object.values(mocks).forEach((m) => m.mockReset());
    mockRole = "owner";
  });
  afterEach(() => vi.useRealTimers());

  it("enforces the plan's repo cap before saving, and shows the server's reason on failure", async () => {
    mocks.getOnboarding.mockResolvedValue(state());
    render(<OnboardingPage />);
    expect(await screen.findByText("1 of 5")).toBeInTheDocument();
    expect(screen.getByText(/2 selected; your plan analyses 1/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm and import" })).toBeDisabled();

    const repos = within(screen.getByRole("list", { name: "Repositories" }));
    fireEvent.click(repos.getByRole("checkbox", { name: "org/two" }));
    mocks.selectOnboardingRepos.mockRejectedValueOnce(new Error('API /onboarding/repos failed: 422 {"detail":"Your plan analyses up to 1 repository."}'));
    fireEvent.click(screen.getByRole("button", { name: "Save selection" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Your plan analyses up to 1 repository.");
    expect(mocks.selectOnboardingRepos).toHaveBeenCalledWith(["r1"]);
  });

  it("confirms the import, polls while importing, and retries a failed repo", async () => {
    const ready = state({ steps: [step("use_case", "done"), step("github", "done"), step("repos", "done"), step("budget", "todo"), step("import", "blocked")] as Onboarding["steps"],
      repos: [state().repos[0], { ...state().repos[1], selected: false }], budget: { ...state().budget, selected_count: 1 } });
    mocks.getOnboarding.mockResolvedValueOnce(ready);
    const importing = { ...ready, budget: { ...ready.budget, confirmed_at: "2026-12-11T10:00:00+00:00" },
      repos: [{ ...ready.repos[0], import_status: "queued" as const }, ready.repos[1]] };
    mocks.confirmOnboardingImport.mockResolvedValue(importing);
    const failed = { ...importing, repos: [{ ...ready.repos[0], import_status: "failed" as const, import_error: "Import failed (RuntimeError).", import_done: 10, import_total: 25 }, ready.repos[1]] };
    mocks.getOnboarding.mockResolvedValue(failed);

    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(<OnboardingPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Confirm and import" }));
    expect(await screen.findByText("Queued")).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(await screen.findByText("Import failed (RuntimeError).")).toBeInTheDocument();
    expect(screen.getByText("10 of 25 commits kept")).toBeInTheDocument();  // R06: progress survives a failure
    mocks.retryOnboardingImport.mockResolvedValue(importing);
    fireEvent.click(screen.getByRole("button", { name: /Retry/ }));
    expect(mocks.retryOnboardingImport).toHaveBeenCalledWith("r1");
    expect(await screen.findByText("Queued")).toBeInTheDocument();
  });

  it("is read-only for people who can't change workspace setup", async () => {
    mockRole = "viewer";
    mocks.getOnboarding.mockResolvedValue(state());
    render(<OnboardingPage />);
    expect(await screen.findByText(/Only a workspace owner or admin/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save selection" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirm and import" })).not.toBeInTheDocument();
    screen.getAllByRole("radio").forEach((r) => expect(r).toBeDisabled());
  });
});
