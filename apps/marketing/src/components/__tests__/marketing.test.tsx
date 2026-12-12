import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SecurityPage from "@/app/security/page";
import PlatformPage from "@/app/platform/page";
import EnterpriseCompliancePage from "@/app/platform/enterprise/page";
import HowItWorksPage from "@/app/how-it-works/page";
import VerificationEnginePage from "@/app/platform/verification-engine/page";
import TeamIntelligencePage from "@/app/platform/team-intelligence/page";
import { Nav } from "@/components/Nav";
import { LiveVerificationShowcase } from "@/components/LiveVerificationShowcase";
import { InteractivePlatformExplorer } from "@/components/InteractivePlatformExplorer";
import { InteractiveEvidenceLedger } from "@/components/InteractiveEvidenceLedger";
import { InteractivePricingEstimator } from "@/components/InteractivePricingEstimator";
import { RoleShowcaseSection } from "@/components/RoleShowcaseSection";
import { EditorialPageHero, VisualShowcaseBand } from "@/components/PageBlocks";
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

describe("reusable studio blocks, visual assets & GSAP interactive explorer", () => {
  it("filters the 25 listed capabilities and never lists hidden products", () => {
    render(<InteractivePlatformExplorer />);
    expect(screen.getByText("Showing 25 capabilities")).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /Team Health|Team Intelligence/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /The Verification Engine \(5\)/i }));
    expect(screen.getByText("Showing 5 capabilities")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /All \(25\)/i }));
    expect(screen.getByText("Showing 25 capabilities")).toBeInTheDocument();
  });

  it("renders EditorialPageHero and VisualShowcaseBand studio artwork assets", () => {
    render(
      <>
        <EditorialPageHero
          eyebrow="Test Eyebrow"
          title="Built for"
          accentText="verification."
          subtitle="Hero subtitle copy."
          media={{ src: "/images/hero-evidence-sculpture.jpg", alt: "Hero sculpture render", caption: "Studio Asset" }}
        />
        <VisualShowcaseBand
          eyebrow="Architecture"
          title="Clean visual"
          subtitle="Band narrative."
          media={{ src: "/images/platform-ecosystem.jpg", alt: "Ecosystem diagram" }}
          highlights={["Read-only scopes", "Zero training egress"]}
        />
      </>,
    );

    expect(screen.getByRole("heading", { name: "Built for verification." })).toBeInTheDocument();
    expect(screen.getByAltText("Hero sculpture render")).toHaveAttribute("src", "/images/hero-evidence-sculpture.jpg");
    expect(screen.getByAltText("Ecosystem diagram")).toHaveAttribute("src", "/images/platform-ecosystem.jpg");
    expect(screen.getByText("Read-only scopes")).toBeInTheDocument();
  });

  it("renders HowItWorksPage, VerificationEnginePage, and TeamIntelligencePage telemetry views", () => {
    const { container: howContainer } = render(<HowItWorksPage />);
    expect(howContainer.textContent).toMatch(/Staged Verification Circuit/i);
    expect(howContainer.textContent).toMatch(/7\. Standups, reports, and digests draft themselves/i);

    const { container: veContainer } = render(<VerificationEnginePage />);
    expect(veContainer.textContent).toMatch(/ENG-409/);
    expect(veContainer.textContent).toMatch(/88 \/ 100/);

    const { container: tiContainer } = render(<TeamIntelligencePage />);
    expect(tiContainer.textContent).toMatch(/11\.0 Hours Total Cycle Time/i);
    expect(tiContainer.textContent).toMatch(/New Value/);
  });

  it("switches ticket specimens in InteractiveEvidenceLedger and estimates seats in InteractivePricingEstimator", () => {
    render(
      <>
        <InteractiveEvidenceLedger />
        <InteractivePricingEstimator />
      </>,
    );

    expect(screen.getByText(/Implement Stripe Webhook Idempotency/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /ENG-412/i }));
    expect(screen.getByText(/Add OAuth Refresh Token Rotation Middleware/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /ENG-419/i }));
    expect(screen.getByText(/Enforce Workspace Tenant Scoping/i)).toBeInTheDocument();

    expect(screen.getByText("8 seats · Client Portal: $0")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Team" }));
    expect(screen.getByText(/Stated Team Direction/i)).toBeInTheDocument();
  });

  it("switches roles interactively inside RoleShowcaseSection", () => {
    render(<RoleShowcaseSection />);
    expect(screen.getByRole("tabpanel", { name: /Founders & Execs/i })).toBeInTheDocument();
    expect(screen.getByText(/Investor Update Draft/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Product Managers/i }));
    expect(screen.getByRole("tabpanel", { name: /Product Managers/i })).toBeInTheDocument();
    expect(screen.getByText(/ENG-123 Moved to Done/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Developers/i }));
    expect(screen.getByRole("tabpanel", { name: /Developers/i })).toBeInTheDocument();
    expect(screen.getByText(/Pre-Drafted Morning Update/i)).toBeInTheDocument();
  });
});

describe("VeriSprint 2.0 positioning (finding C1)", () => {
  it("names no competitor anywhere in the marketing source", async () => {
    const { readdirSync, readFileSync, statSync } = await import("node:fs");
    const { join } = await import("node:path");
    const files: string[] = [];
    const walk = (dir: string) => {
      for (const name of readdirSync(dir)) {
        const p = join(dir, name);
        if (name === "__tests__") continue;
        if (statSync(p).isDirectory()) walk(p);
        else if (/\.(tsx?|mdx?)$/.test(name)) files.push(p);
      }
    };
    walk(join(process.cwd(), "src"));
    const banned = /jellyfish|linearb|gitclear|swarmia|allstacks|pluralsight flow|waydev|haystack/i;
    const hits = files.filter((f) => banned.test(readFileSync(f, "utf8")));
    expect(hits).toEqual([]);
  });

  it("redirects the hidden product pages to the platform overview", async () => {
    const config = (await import("../../../next.config")).default;
    const redirects = await config.redirects!();
    for (const source of ["/platform/team-intelligence", "/platform/team-health"]) {
      expect(redirects).toContainEqual({ source, destination: "/platform", permanent: false });
    }
  });
});

describe("example data and statistics (R17)", () => {
  it("labels every product mockup with figures as example data", () => {
    for (const C of [LiveVerificationShowcase, InteractivePlatformExplorer, InteractiveEvidenceLedger]) {
      const { unmount } = render(<C />);
      expect(screen.getAllByText("Example data").length).toBeGreaterThan(0);
      unmount();
    }
  });

  it("labels the homepage showcase cards and the features mock panels", async () => {
    const { readFileSync } = await import("node:fs");
    const { join } = await import("node:path");
    const read = (p: string) => readFileSync(join(process.cwd(), "src", p), "utf8");
    // Every DeckCard (one per homepage showcase item) and every features mock panel renders the badge.
    expect(read("components/StickyShowcaseStack.tsx")).toMatch(/<ExampleBadge[^>]*\/>/);
    expect(read("app/features/page.tsx")).toMatch(/f\.mock\.label[\s\S]{0,200}<ExampleBadge/);
  });

  it("makes no unsourced timing or outcome statistic on served pages", async () => {
    const { readFileSync } = await import("node:fs");
    const { join } = await import("node:path");
    const platform = readFileSync(join(process.cwd(), "src/app/platform/page.tsx"), "utf8");
    expect(platform).not.toMatch(/\d+\s+days before/);
  });
});
