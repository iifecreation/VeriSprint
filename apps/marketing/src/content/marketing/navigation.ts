import { PAGE_BY_ROUTE } from "./pages-data";

export interface NavItem {
  href: string;
  label: string;
  description?: string;
}

export interface NavGroup {
  id: string;
  label: string;
  featured?: {
    eyebrow: string;
    title: string;
    description: string;
    href: string;
    cta: string;
  };
  items: NavItem[];
}

function publishedOnly(items: NavItem[]): NavItem[] {
  return items.filter((item) => {
    const spec = PAGE_BY_ROUTE.get(item.href);
    return spec ? !spec.noindex && spec.publicationStatus === "published" : false;
  });
}

/**
 * Primary desktop & mobile navigation groups.
 * Draft legal pages and gated P1/P2 pages are automatically filtered out of
 * primary navigation per 04_PUBLICATION_AND_RELEASE.md & routes.csv.
 */
export const NAV_GROUPS: NavGroup[] = [
  {
    id: "product",
    label: "Product",
    featured: {
      eyebrow: "Illustrative specimen",
      title: "Inspect an example report",
      description: "See how requirements, code evidence, blocked checks, and human decisions appear in one versioned record.",
      href: "/sample-report",
      cta: "View example report",
    },
    items: publishedOnly([
      { href: "/product", label: "Platform overview", description: "Shared workflow from requirement to sign-off" },
      { href: "/how-it-works", label: "How it works", description: "Four-step verification model and boundaries" },
      { href: "/product/application-auditor", label: "Application auditor", description: "In-scope code, auth, and integration checks" },
      { href: "/product/requirements-verification", label: "Requirements verification", description: "Map PRDs and criteria to concrete evidence" },
      { href: "/product/delivery-verification", label: "Delivery verification", description: "Shared milestone sign-off for agencies and clients" },
      { href: "/product/evidence-reports", label: "Evidence and reports", description: "Versioned reports with explicit limitations" },
      { href: "/product/production-readiness", label: "Production readiness", description: "Pre-release gates without false certification" },
      { href: "/product/pull-request-verification", label: "Pull request verification" },
      { href: "/product/ai-agent-verification", label: "AI agent verification" },
      { href: "/product/continuous-assurance", label: "Continuous assurance" },
    ]),
  },
  {
    id: "solutions",
    label: "Solutions",
    featured: {
      eyebrow: "Start with a scoped review",
      title: "Not sure which workflow fits?",
      description: "Tell us about your project and the delivery decision you need to make.",
      href: "/demo",
      cta: "Request a demo",
    },
    items: publishedOnly([
      { href: "/solutions", label: "All solutions", description: "Choose a workflow by team and delivery model" },
      { href: "/solutions/ai-builders", label: "AI builders", description: "Verify AI-generated apps against original prompts" },
      { href: "/solutions/agencies", label: "Software agencies", description: "Turn milestones into inspectable client proof" },
      { href: "/solutions/founders", label: "Founders", description: "Verify outsourced deliveries before sign-off" },
      { href: "/solutions/engineering-teams", label: "Engineering teams" },
      { href: "/solutions/procurement", label: "Procurement and vendor teams" },
    ]),
  },
  {
    id: "resources",
    label: "Resources",
    featured: {
      eyebrow: "Practical guides",
      title: "Production readiness checklist",
      description: "Functional, data, security, and operational checks before approving a release.",
      href: "/resources/production-readiness-checklist",
      cta: "Read the checklist",
    },
    items: publishedOnly([
      { href: "/resources", label: "Resources hub", description: "Guides for audits, milestones, and evidence" },
      { href: "/resources/production-readiness-checklist", label: "Production readiness checklist" },
      { href: "/resources/verify-ai-generated-apps", label: "Verify AI-generated apps" },
      { href: "/resources/milestone-acceptance", label: "Milestone acceptance guide" },
      { href: "/resources/evidence-guide", label: "Understanding evidence" },
      { href: "/docs", label: "Documentation", description: "Setup steps and verification concepts" },
      { href: "/docs/quickstart", label: "Quickstart" },
      { href: "/docs/github", label: "GitHub setup" },
      { href: "/integrations", label: "Integrations", description: "Permissions, events, and honest availability" },
      { href: "/integrations/github", label: "GitHub integration" },
      { href: "/sample-report", label: "Example report" },
      { href: "/changelog", label: "Changelog" },
    ]),
  },
  {
    id: "trust",
    label: "Trust",
    featured: {
      eyebrow: "Honest boundaries",
      title: "AI transparency",
      description: "Where models assist, how deterministic rules decide, and where human review stays mandatory.",
      href: "/trust/ai-transparency",
      cta: "Read AI transparency",
    },
    items: publishedOnly([
      { href: "/trust", label: "Trust center", description: "Security controls, AI boundaries, and transparency" },
      { href: "/trust/security", label: "Security", description: "Repository scope, isolation, and access controls" },
      { href: "/trust/compliance", label: "Compliance", description: "Current control maturity — no false badges" },
      { href: "/trust/data-handling", label: "Data handling & retention", description: "Categories, retention, and erasure workflow" },
      { href: "/trust/ai-transparency", label: "AI transparency", description: "Deterministic rules and human adjudication" },
      { href: "/status", label: "Service status", description: "Live observed readiness probe" },
    ]),
  },
];

export const FOOTER_COLUMNS = [
  {
    heading: "Product",
    links: publishedOnly([
      { href: "/product", label: "Platform overview" },
      { href: "/how-it-works", label: "How it works" },
      { href: "/product/application-auditor", label: "Application auditor" },
      { href: "/product/requirements-verification", label: "Requirements verification" },
      { href: "/product/delivery-verification", label: "Delivery verification" },
      { href: "/product/evidence-reports", label: "Evidence and reports" },
      { href: "/product/production-readiness", label: "Production readiness" },
      { href: "/pricing", label: "Pricing" },
    ]),
  },
  {
    heading: "Solutions",
    links: publishedOnly([
      { href: "/solutions", label: "Solutions overview" },
      { href: "/solutions/ai-builders", label: "AI builders" },
      { href: "/solutions/agencies", label: "Software agencies" },
      { href: "/solutions/founders", label: "Founders" },
      { href: "/sample-report", label: "Example report" },
      { href: "/demo", label: "Request a demo" },
    ]),
  },
  {
    heading: "Resources & Docs",
    links: publishedOnly([
      { href: "/resources", label: "Resources hub" },
      { href: "/resources/production-readiness-checklist", label: "Production readiness checklist" },
      { href: "/resources/verify-ai-generated-apps", label: "Verify AI-generated apps" },
      { href: "/resources/milestone-acceptance", label: "Milestone acceptance guide" },
      { href: "/resources/evidence-guide", label: "Understanding evidence" },
      { href: "/docs", label: "Documentation" },
      { href: "/integrations", label: "Integrations" },
    ]),
  },
  {
    heading: "Trust & Company",
    links: publishedOnly([
      { href: "/trust", label: "Trust center" },
      { href: "/trust/security", label: "Security" },
      { href: "/trust/compliance", label: "Compliance" },
      { href: "/trust/data-handling", label: "Data handling" },
      { href: "/trust/ai-transparency", label: "AI transparency" },
      { href: "/status", label: "Service status" },
      { href: "/about", label: "About" },
      { href: "/contact", label: "Contact" },
    ]),
  },
];
