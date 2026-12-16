import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ALL_PAGES, getPageByRoute, getPublishedPages } from "@/content/marketing/pages-data";
import { FOOTER_COLUMNS, NAV_GROUPS } from "@/content/marketing/navigation";
import { buildPageMetadata } from "@/lib/metadata";
import sitemap from "@/app/sitemap";
import { Nav } from "@/components/Nav";
import { PageRenderer } from "@/components/marketing/PageRenderer";
import { LeadForm } from "@/components/marketing/LeadForm";
import { LivePricingSection } from "@/components/marketing/LivePricingSection";
import { LiveStatusSection } from "@/components/marketing/LiveStatusSection";
import { SampleReportInteractive } from "@/components/marketing/SampleReportInteractive";

vi.mock("next/navigation", () => ({
  usePathname: () => "/product",
}));

afterEach(() => {
  vi.restoreAllMocks();
});

describe("VeriSprint 2.0 54-route registry & SEO invariants", () => {
  it("contains all 54 specified routes with unique routes, titles, and existing assets", () => {
    expect(ALL_PAGES).toHaveLength(54);
    const routes = new Set(ALL_PAGES.map((p) => p.route));
    const titles = new Set(ALL_PAGES.map((p) => p.metaTitle));
    expect(routes.size).toBe(54);
    expect(titles.size).toBe(54);

    const publicDir = join(process.cwd(), "public");
    for (const page of ALL_PAGES) {
      expect(page.h1.length).toBeGreaterThan(3);
      expect(page.sections.length).toBeGreaterThan(0);
      expect(existsSync(join(publicDir, page.ogImage))).toBe(true);
      if (page.heroAsset) {
        expect(existsSync(join(publicDir, page.heroAsset))).toBe(true);
      }
      const meta = buildPageMetadata(page);
      expect(meta.title).toBe(page.metaTitle);
      if (page.noindex) {
        expect(meta.robots).toEqual({ index: false, follow: false });
      } else {
        expect(meta.robots).toEqual({ index: true, follow: true });
      }
    }
  });

  it("excludes draft legal and gated P1/P2 routes from sitemap, nav, and footer", () => {
    const publishedRoutes = new Set(getPublishedPages().map((p) => p.route));
    const sm = sitemap();
    expect(sm.length).toBe(publishedRoutes.size);

    for (const group of NAV_GROUPS) {
      for (const item of group.items) {
        expect(publishedRoutes.has(item.href)).toBe(true);
      }
    }
    for (const col of FOOTER_COLUMNS) {
      for (const link of col.links) {
        expect(publishedRoutes.has(link.href)).toBe(true);
      }
    }
  });
});

describe("Accessible global navigation", () => {
  it("renders disclosure buttons (not role=menu), opens mega-menu and mobile sheet", () => {
    render(<Nav />);
    const productBtn = screen.getByRole("button", { name: "Product" });
    expect(productBtn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(productBtn);
    expect(productBtn).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: /Platform overview/i })).toBeInTheDocument();
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(productBtn).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    expect(screen.getByRole("dialog", { name: "Mobile navigation" })).toBeInTheDocument();
  });
});

describe("Real backend integration islands (no fake success or fabricated data)", () => {
  it("LeadForm validates fields and persists to POST /contact returning reference ID", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ id: "msg-12345" }), { status: 200 }),
    );

    render(<LeadForm kind="demo" />);
    fireEvent.click(screen.getByRole("button", { name: "Submit request" }));
    expect(screen.getByText(/Enter your name/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/^Name/i), { target: { value: "Ada Lovelace" } });
    fireEvent.change(screen.getByLabelText(/^Email/i), { target: { value: "ada@example.com" } });
    fireEvent.change(screen.getByLabelText(/Project scope/i), {
      target: { value: "Need a pre-release audit of our payments and auth flows." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit request" }));

    expect(await screen.findByText(/Your request was received/i)).toBeInTheDocument();
    expect(screen.getByText("msg-12345")).toBeInTheDocument();
  });

  it("LivePricingSection renders honest quote-only fallback when no provider prices exist", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }));
    render(<LivePricingSection />);
    expect(await screen.findByText(/Online checkout isn't open yet/i)).toBeInTheDocument();
  });

  it("LiveStatusSection renders explicit Unknown status when API is unreachable", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new Error("network down"));
    render(<LiveStatusSection />);
    expect(await screen.findByText(/Status unknown/i)).toBeInTheDocument();
  });

  it("SampleReportInteractive labels fictional specimen and filters verdicts", () => {
    render(<SampleReportInteractive />);
    expect(screen.getAllByText(/Illustrative example — not a live customer report/i).length).toBeGreaterThan(0);
    expect(screen.getByText("REQ-01")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Contradicted (1)" }));
    expect(screen.getByText("REQ-01")).toBeInTheDocument();
    expect(screen.queryByText("REQ-02")).not.toBeInTheDocument();
  });
});

describe("Draft legal banners, positioning & redirects", () => {
  it("renders DRAFT legal review banner on /legal/privacy and illustrative notice on /", () => {
    const privacy = getPageByRoute("/legal/privacy")!;
    const { unmount } = render(<PageRenderer spec={privacy} />);
    expect(screen.getByText(/DRAFT — Pending legal counsel review/i)).toBeInTheDocument();
    unmount();

    const home = getPageByRoute("/")!;
    render(<PageRenderer spec={home} />);
    expect(screen.getByRole("heading", { level: 1, name: home.h1 })).toBeInTheDocument();
    expect(screen.getAllByText(/Illustrative example — not a live customer report/i).length).toBeGreaterThan(0);
  });

  it("names no competitor anywhere in marketing source", () => {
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

  it("redirects legacy engineering-analytics and top-level legal/security URLs", async () => {
    const config = (await import("../../../next.config")).default;
    const redirects = await config.redirects!();
    expect(redirects).toContainEqual({ source: "/platform/team-intelligence", destination: "/product", permanent: false });
    expect(redirects).toContainEqual({ source: "/platform", destination: "/product", permanent: false });
    expect(redirects).toContainEqual({ source: "/privacy", destination: "/legal/privacy", permanent: false });
    expect(redirects).toContainEqual({ source: "/security", destination: "/trust/security", permanent: false });
  });
});
