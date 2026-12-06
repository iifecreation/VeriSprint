import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SecurityPage from "@/app/security/page";
import PlatformPage from "@/app/platform/page";
import EnterpriseCompliancePage from "@/app/platform/enterprise/page";
import { Nav } from "@/components/Nav";
import { LiveVerificationShowcase } from "@/components/LiveVerificationShowcase";
import { PageHeader, Section } from "@/components/ui";

vi.mock("next/navigation", () => ({
  usePathname: () => "/platform",
}));

describe("marketing UI primitives & navigation", () => {
  it("renders PageHeader title and subtitle", () => {
    render(
      <Section>
        <PageHeader title="VeriSprint" subtitle="Evidence-backed delivery tracking." />
      </Section>,
    );
    expect(screen.getByRole("heading", { name: "VeriSprint" })).toBeInTheDocument();
    expect(screen.getByText("Evidence-backed delivery tracking.")).toBeInTheDocument();
  });

  it("renders updated primary navigation with current page indicator and mobile menu toggle", () => {
    render(<Nav />);
    const platformLink = screen.getByRole("link", { name: "Platform" });
    expect(platformLink).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Features" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "How it works" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Pricing" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Resources" })).toBeInTheDocument();

    const toggleBtn = screen.getByRole("button", { name: "Open menu" });
    fireEvent.click(toggleBtn);
    expect(screen.getByRole("navigation", { name: "Mobile" })).toBeInTheDocument();
  });

  it("switches interactive hero showcase tabs cleanly", async () => {
    render(<LiveVerificationShowcase />);
    expect(screen.getByText(/Idempotent webhook replay/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Claimed vs\. Shipped/i }));
    expect(await screen.findByText(/Claimed Done in Linear/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /AI Repo Chat/i }));
    expect(await screen.findByText(/pgvector \+ FTS Evidence Answer/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Client Portal/i }));
    expect(await screen.findByText(/Zero source code exposed/i)).toBeInTheDocument();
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
