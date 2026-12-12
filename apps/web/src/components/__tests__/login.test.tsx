import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

const mocks = vi.hoisted(() => ({ login: vi.fn() }));
vi.mock("@/lib/api", async (orig) => {
  const actual = await orig<typeof import("@/lib/api")>();
  return { ...actual, api: { login: (...a: unknown[]) => mocks.login(...a) } };
});
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("next/image", () => ({ default: (p: { alt: string }) => <span>{p.alt}</span> }));

import LoginPage from "@/app/(auth)/login/page";

describe("LoginPage errors", () => {
  beforeEach(() => mocks.login.mockReset());

  it.each([
    ['API /auth/login failed: 401 {"detail":"Invalid email or password"}', "Invalid email or password."],
    ['API /auth/login failed: 429 {"detail":"Too many attempts. Try again in 120 seconds."}', "Too many attempts. Try again in 120 seconds."],
    ["Failed to fetch", "Couldn't sign you in. Check your connection and try again."],
  ])("explains %s", async (message, shown) => {
    mocks.login.mockRejectedValueOnce(new Error(message));
    render(<LoginPage />);
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "dev@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "pw" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect((await screen.findByRole("alert")).textContent).toBe(shown);
  });
});
