import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import ChatPage from "@/app/(app)/chat/page";

const mocks = vi.hoisted(() => ({ repoChat: vi.fn() }));
const state = vi.hoisted(() => ({ role: "developer" }));

vi.mock("@/lib/auth", async (orig) => ({
  ...(await orig<typeof import("@/lib/auth")>()),
  useAccessTokenClaims: () => ({ role: state.role, workspace_id: "ws-1", sub: "u-1" }),
}));
vi.mock("@/components/RepoPicker", () => ({
  RepoPicker: ({ onChange }: { onChange: (id: string) => void }) => (
    <button type="button" onClick={() => onChange("repo-1")}>
      Select Repo
    </button>
  ),
}));
vi.mock("@/lib/api", async (orig) => {
  const actual = await orig<typeof import("@/lib/api")>();
  return { apiErrorDetail: actual.apiErrorDetail, api: { repoChat: (...a: unknown[]) => mocks.repoChat(...a) } };
});

async function ask(text: string) {
  fireEvent.change(screen.getByPlaceholderText(/Ask a question/), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: /Ask/ }));
}

describe("Repo chat page", () => {
  beforeEach(() => {
    mocks.repoChat.mockReset();
    state.role = "developer";
  });

  it("shows numbered sources with ticket, path, line range and ref", async () => {
    mocks.repoChat.mockResolvedValue({
      answer: "Refunds reverse card charges [1].",
      abstained: false,
      abstain_reason: null,
      citations: [{ n: 1, evidence_id: "e1", kind: "summary", description: "Added a refund endpoint", ticket_key: "CHK-7",
        file_path: "app/pay/refunds.py", line_range: "10-48", ref: "commit 1a2b3c4", created_at: "2026-12-01T00:00:00Z" }],
    });
    render(<ChatPage />);
    fireEvent.click(screen.getByText("Select Repo"));
    await ask("Which ticket added refunds?");
    expect(await screen.findByText("Refunds reverse card charges [1].")).toBeInTheDocument();
    expect(mocks.repoChat).toHaveBeenCalledWith("repo-1", "Which ticket added refunds?");
    const sources = within(screen.getByRole("list", { name: "Sources" }));
    expect(sources.getByText("CHK-7 · app/pay/refunds.py:10-48 · commit 1a2b3c4")).toBeInTheDocument();
  });

  it("marks abstentions as not answered and shows the server's reason on errors", async () => {
    mocks.repoChat.mockResolvedValueOnce({ answer: "I couldn't find evidence.", abstained: true,
      abstain_reason: "no_relevant_evidence", citations: [] });
    render(<ChatPage />);
    fireEvent.click(screen.getByText("Select Repo"));
    await ask("How is Kubernetes configured?");
    expect(await screen.findByText("Not answered")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Sources" })).not.toBeInTheDocument();

    mocks.repoChat.mockRejectedValueOnce(new Error('503 {"detail":"Repo chat needs an LLM provider"}'));
    await ask("Anything?");
    expect(await screen.findByText("Repo chat needs an LLM provider")).toBeInTheDocument();
  });

  it("disables asking for viewers", () => {
    state.role = "viewer";
    render(<ChatPage />);
    fireEvent.click(screen.getByText("Select Repo"));
    expect(screen.getByPlaceholderText("Viewer accounts can't ask questions")).toBeDisabled();
    expect(screen.getByRole("button", { name: /Ask/ })).toBeDisabled();
  });
});
