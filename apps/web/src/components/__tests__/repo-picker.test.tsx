import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { RepoPicker } from "../RepoPicker";

const mockListRepos = vi.fn();

vi.mock("@/lib/api", () => ({
  API_BASE_URL: "http://localhost:58000",
  api: {
    listRepos: (...args: unknown[]) => mockListRepos(...args),
  },
}));

vi.mock("@/lib/auth", () => ({
  useAccessTokenClaims: () => ({ sub: "u1", workspace_id: "w1", role: "workspace_admin" }),
}));

describe("RepoPicker", () => {
  beforeEach(() => {
    window.localStorage.clear();
    mockListRepos.mockReset();
  });

  it("restores stored repository selection from localStorage and persists changes", async () => {
    window.localStorage.setItem("verisprint_selected_repo_id", "repo-2");
    mockListRepos.mockResolvedValue([
      { id: "repo-1", full_name: "acme/api", default_branch: "main", is_active: true, slack_channel_id: null, service_id: null },
      { id: "repo-2", full_name: "acme/web", default_branch: "main", is_active: true, slack_channel_id: null, service_id: null },
    ]);

    const onChange = vi.fn();
    render(<RepoPicker selectedRepoId={null} onChange={onChange} />);

    await waitFor(() => expect(onChange).toHaveBeenCalledWith("repo-2"));

    const select = screen.getByLabelText("Select repository");
    fireEvent.change(select, { target: { value: "repo-1" } });

    expect(onChange).toHaveBeenCalledWith("repo-1");
    expect(window.localStorage.getItem("verisprint_selected_repo_id")).toBe("repo-1");
  });

  it("falls back to first repo when stored repo is no longer present", async () => {
    window.localStorage.setItem("verisprint_selected_repo_id", "stale-repo");
    mockListRepos.mockResolvedValue([
      { id: "repo-1", full_name: "acme/api", default_branch: "main", is_active: true, slack_channel_id: null, service_id: null },
    ]);

    const onChange = vi.fn();
    render(<RepoPicker selectedRepoId={null} onChange={onChange} />);

    await waitFor(() => expect(onChange).toHaveBeenCalledWith("repo-1"));
    expect(window.localStorage.getItem("verisprint_selected_repo_id")).toBe("repo-1");
  });
});
