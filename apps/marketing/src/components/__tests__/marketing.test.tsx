import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SecurityPage from "@/app/security/page";
import PlatformPage from "@/app/platform/page";
import EnterpriseCompliancePage from "@/app/platform/enterprise/page";
import { PageHeader, Section } from "@/components/ui";

vi.mock("next/navigation", () => ({
  usePathname: () => "/platform",
}));

describe("marketing UI primitives", () => {
  it("renders PageHeader title and subtitle", () => {
    render(
      <Section>
        <PageHeader title="VeriSprint" subtitle="Evidence-backed delivery tracking." />
      </Section>,
    );
    expect(screen.getByRole("heading", { name: "VeriSprint" })).toBeInTheDocument();
    expect(screen.getByText("Evidence-backed delivery tracking.")).toBeInTheDocument();
  });
});

describe("marketing product & security claim accuracy", () => {
  it("states SOC 2 non-certification plainly on the Security page", () => {
    const { container } = render(<SecurityPage />);
    expect(screen.getByRole("heading", { name: /trusted with your commit history/i })).toBeInTheDocument();
    expect(container.textContent).toMatch(/don't yet hold formal certifications like SOC 2/i);
  });

  it("describes AI Diff Analysis without overstating AST parsing on the Platform page", () => {
    const { container } = render(<PlatformPage />);
    expect(container.textContent).toMatch(/AI Diff Analysis/);
    expect(container.textContent).not.toMatch(/AST & Semantic Analysis/);
    expect(container.textContent).not.toMatch(/12 languages supported/i);
  });

  it("accurately states OIDC/SCIM support and SAML non-implementation on the Enterprise page", () => {
    const { container } = render(<EnterpriseCompliancePage />);
    expect(container.textContent).toMatch(/OIDC single sign-on/i);
    expect(container.textContent).toMatch(/SAML 2\.0 is not yet implemented/i);
  });
});
