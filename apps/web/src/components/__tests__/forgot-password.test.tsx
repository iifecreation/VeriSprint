import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

const mocks = vi.hoisted(() => ({ requestPasswordReset: vi.fn() }));
vi.mock("@/lib/api", async (orig) => {
  const actual = await orig<typeof import("@/lib/api")>();
  return { apiErrorDetail: actual.apiErrorDetail, api: { requestPasswordReset: (...a: unknown[]) => mocks.requestPasswordReset(...a) } };
});
vi.mock("next/image", () => ({ default: (p: { alt: string }) => <span>{p.alt}</span> }));

import ForgotPasswordPage from "@/app/(auth)/forgot-password/page";

function submit(email = "dev@example.com") {
  render(<ForgotPasswordPage />);
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: email } });
  fireEvent.click(screen.getByRole("button", { name: "Send reset link" }));
}

describe("ForgotPasswordPage (A06)", () => {
  beforeEach(() => mocks.requestPasswordReset.mockReset());

  it("shows the uniform message when the request succeeds", async () => {
    mocks.requestPasswordReset.mockResolvedValue({ ok: true, message: "" });
    submit();
    expect(await screen.findByText(/If that email has an account, a reset link is on its way/)).toBeTruthy();
  });

  it("says email reset is unavailable instead of claiming a link was sent", async () => {
    mocks.requestPasswordReset.mockRejectedValueOnce(new Error(
      'API 503: {"detail":"Password reset by email isn\'t available on this server yet. Ask your workspace admin to reset your access."}'));
    submit();
    expect((await screen.findByRole("alert")).textContent).toMatch(/isn't available on this server yet/);
    await waitFor(() => expect(screen.queryByText(/reset link is on its way/)).toBeNull());
  });
});
