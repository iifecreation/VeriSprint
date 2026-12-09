import { describe, it, expect, afterEach } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import AuthLayout from "@/app/(auth)/layout";
import { MARKETING_URL } from "@/lib/config";

afterEach(() => {
  cleanup();
});

describe("AuthLayout branding and navigation", () => {
  it("renders the VeriSprint logo and links back to the marketing homepage", () => {
    render(
      <AuthLayout>
        <p>Sign in content</p>
      </AuthLayout>,
    );

    const logo = screen.getByAltText("VeriSprint logo");
    expect(logo).toHaveAttribute("src", "/verisprint-color-logo.svg");

    const backLink = screen.getByRole("link", { name: /back to home/i });
    expect(backLink).toHaveAttribute("href", MARKETING_URL);
  });
});
