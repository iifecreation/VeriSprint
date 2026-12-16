import Link from "next/link";
import { ArrowRight, CheckCircle2, ChevronRight, FileWarning, ShieldAlert } from "lucide-react";
import {
  getPageByRoute,
  getPagesByPrefix,
  type PageSectionSpec,
  type PageSpec,
} from "@/content/marketing/pages-data";
import { CAPABILITY_REGISTRY, getCapabilityBadge } from "@/content/marketing/capabilities";
import { buildArticleJsonLd, buildBreadcrumbJsonLd } from "@/lib/metadata";
import { LeadForm } from "./LeadForm";
import { LivePricingSection } from "./LivePricingSection";
import { LiveStatusSection } from "./LiveStatusSection";
import { SampleReportInteractive } from "./SampleReportInteractive";
import { EvidenceProofPanel } from "./EvidenceProofPanel";
import { CodeSnippetCard } from "./CodeSnippetCard";

function splitStructuredItems(copy: string): Array<{ title?: string; body: string }> {
  // Split sentence- or semicolon-delimited items that carry "Label: description" structure
  const chunks = copy
    .split(/(?<=\.)\s+(?=[A-Z][^.:]{2,48}:)|;\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
  if (chunks.length < 2) {
    return [{ body: copy }];
  }
  return chunks.map((chunk) => {
    const colonIdx = chunk.indexOf(":");
    if (colonIdx > 1 && colonIdx < 52) {
      return {
        title: chunk.slice(0, colonIdx).trim(),
        body: chunk.slice(colonIdx + 1).trim(),
      };
    }
    return { body: chunk };
  });
}

function getBreadcrumbs(spec: PageSpec): Array<{ name: string; href: string }> {
  if (spec.route === "/") return [];
  const parts = spec.route.split("/").filter(Boolean);
  const crumbs: Array<{ name: string; href: string }> = [{ name: "Home", href: "/" }];
  if (parts.length > 1) {
    const parentRoute = `/${parts[0]}`;
    const parent = getPageByRoute(parentRoute);
    if (parent) {
      crumbs.push({ name: parent.name, href: parent.route });
    }
  }
  crumbs.push({ name: spec.name, href: spec.route });
  return crumbs;
}

function routeCapabilityId(route: string): string | null {
  if (route === "/integrations/github" || route === "/docs/github") return "github_app";
  if (route === "/integrations/jira") return "jira_sync";
  if (route === "/integrations/linear") return "linear_sync";
  if (route === "/integrations/agents" || route === "/docs/agent-verification" || route === "/product/ai-agent-verification") {
    return "agent_mcp";
  }
  if (route === "/pricing") return "billing_checkout";
  if (route === "/product/application-auditor") return "verification_engine_v2";
  if (route === "/status") return "status_monitor";
  return null;
}

function slugifyId(text: string, idx: number): string {
  const base = text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 48);
  return base ? `${base}-${idx}` : `section-${idx}`;
}

function RenderSection({
  section,
  index,
  spec,
}: {
  section: PageSectionSpec;
  index: number;
  spec: PageSpec;
}) {
  const id = slugifyId(section.heading, index);
  const items = splitStructuredItems(section.copy);

  if (section.kind === "table") {
    const rows = items.length > 1
      ? items
      : section.copy
          .split(/;\s+|\.\s+/)
          .map((s) => s.trim())
          .filter(Boolean)
          .map((body) => ({ title: undefined, body }));
    return (
      <section id={id} className="border-t border-[var(--vs-border)] py-[var(--vs-section)]">
        <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
          <h2 className="max-w-3xl font-heading text-[var(--vs-heading-section)] font-bold leading-tight text-[var(--vs-ink)]">
            {section.heading}
          </h2>
          <div className="mt-8 overflow-x-auto rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)]">
            <table className="w-full border-collapse text-left text-sm">
              <caption className="sr-only">{section.heading}</caption>
              <thead className="border-b border-[var(--vs-border)] bg-[var(--background-alt)] text-xs font-semibold uppercase tracking-wider text-[var(--vs-text-secondary)]">
                <tr>
                  <th scope="col" className="px-5 py-3.5">Dimension / Requirement</th>
                  <th scope="col" className="px-5 py-3.5">Details &amp; Policy</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--vs-border)]">
                {rows.map((r, i) => (
                  <tr key={i}>
                    <th scope="row" className="px-5 py-4 font-semibold text-[var(--vs-ink)]">
                      {r.title ?? `Item ${i + 1}`}
                    </th>
                    <td className="px-5 py-4 text-[var(--vs-text-secondary)]">{r.body}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    );
  }

  if (section.kind === "code") {
    const sampleJson = JSON.stringify(
      {
        endpoint: "POST /v2/verifications (conceptual preview)",
        repository_ref: "org/repo@<commit-sha>",
        requirement_ids: ["REQ-01", "REQ-02"],
        mode: "advisory",
        note: "Asynchronous run — human sign-off required for release approval",
      },
      null,
      2,
    );
    return (
      <section id={id} className="border-t border-[var(--vs-border)] py-[var(--vs-section)]">
        <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
          <div className="grid items-start gap-8 lg:grid-cols-12">
            <div className="lg:col-span-5">
              <h2 className="font-heading text-[var(--vs-heading-section)] font-bold leading-tight text-[var(--vs-ink)]">
                {section.heading}
              </h2>
              <p className="mt-4 text-base leading-relaxed text-[var(--vs-text-secondary)]">{section.copy}</p>
            </div>
            <div className="min-w-0 lg:col-span-7">
              <CodeSnippetCard
                title="Conceptual API / MCP payload"
                caption="Illustrative schema — contract tests and auth scopes required before GA"
                code={sampleJson}
              />
            </div>
          </div>
        </div>
      </section>
    );
  }

  if (section.kind === "split") {
    return (
      <section id={id} className="border-t border-[var(--vs-border)] py-[var(--vs-section)]">
        <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
          <div className="grid items-center gap-10 lg:grid-cols-12">
            <div className="lg:col-span-6">
              <h2 className="font-heading text-[var(--vs-heading-section)] font-bold leading-tight text-[var(--vs-ink)]">
                {section.heading}
              </h2>
              <p className="mt-4 text-base leading-relaxed text-[var(--vs-text-secondary)]">{section.copy}</p>
            </div>
            <div className="lg:col-span-6">
              <EvidenceProofPanel assetPath={spec.heroAsset ?? "/marketing/overview.png"} />
            </div>
          </div>
        </div>
      </section>
    );
  }

  if (section.kind === "feed") {
    const releases =
      spec.route === "/changelog"
        ? [
            {
              version: "v2.0.0-alpha.1 (Pre-release)",
              date: "2026-12-16",
              summary:
                "Hybrid verification engine v2 (deterministic diff, wiring, feature-flag, test-quality, and prompt-injection checks with optional bounded AI judge) behind VERIFICATION_ENGINE_VERSION flag; 54-route VeriSprint 2.0 public website.",
              limitation: "Advisory mode only; awaiting human-labelled blind holdout benchmark and legal counsel sign-off.",
            },
            {
              version: "v2.0.0-phase1-7 (Foundation)",
              date: "2026-12-14",
              summary:
                "Tenant isolation, operator MFA, workspace erasure, versioned reports, and WCAG 2.2 AA accessibility hardening across web and admin apps.",
              limitation: "Staging runner, live Resend delivery, GitHub checks: write, and Stripe checkout remain blocked/on hold.",
            },
          ]
        : [];
    return (
      <section id={id} className="border-t border-[var(--vs-border)] py-[var(--vs-section)]">
        <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
          <h2 className="font-heading text-[var(--vs-heading-section)] font-bold leading-tight text-[var(--vs-ink)]">
            {section.heading}
          </h2>
          <p className="mt-3 max-w-3xl text-sm text-[var(--vs-text-secondary)]">{section.copy}</p>
          {releases.length > 0 && (
            <ol className="mt-8 space-y-4">
              {releases.map((rel) => (
                <li
                  key={rel.version}
                  className="rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-6"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="font-heading text-lg font-bold text-[var(--vs-ink)]">{rel.version}</h3>
                    <time className="font-mono text-xs text-[var(--vs-text-secondary)]">{rel.date}</time>
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-[var(--vs-ink)]">{rel.summary}</p>
                  <p className="mt-2 text-xs text-[var(--vs-warning)]">
                    <strong>Known limitation:</strong> {rel.limitation}
                  </p>
                </li>
              ))}
            </ol>
          )}
        </div>
      </section>
    );
  }

  if (section.kind === "cta") {
    return (
      <section id={id} className="border-t border-[var(--vs-border)] py-[var(--vs-section)]">
        <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
          <div className="rounded-[var(--vs-radius-panel)] bg-[var(--vs-dark)] p-8 text-[var(--vs-dark-ink)] sm:p-12">
            <h2 className="max-w-2xl font-heading text-[var(--vs-heading-section)] font-bold leading-tight text-white">
              {section.heading}
            </h2>
            <p className="mt-4 max-w-2xl text-base leading-relaxed text-[var(--vs-dark-muted)]">{section.copy}</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                href="/demo"
                className="inline-flex min-h-[48px] items-center gap-2 rounded-[var(--vs-radius-control)] bg-[var(--vs-accent)] px-6 py-3 text-sm font-bold text-[var(--vs-ink)] transition-colors hover:bg-white"
              >
                <span>Request demo</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              <Link
                href="/sample-report"
                className="inline-flex min-h-[48px] items-center rounded-[var(--vs-radius-control)] border border-[var(--dark-line)] bg-[var(--vs-dark-surface)] px-6 py-3 text-sm font-semibold text-white transition-colors hover:bg-[var(--vs-primary)]"
              >
                Example report
              </Link>
            </div>
          </div>
        </div>
      </section>
    );
  }

  if (section.kind === "proof") {
    return (
      <section id={id} className="bg-[var(--vs-dark)] py-[var(--vs-section)] text-[var(--vs-dark-ink)]">
        <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
          <div className="max-w-3xl">
            <p className="text-xs font-semibold uppercase tracking-wider text-[var(--vs-accent)]">Evidence principle</p>
            <h2 className="mt-3 font-heading text-[var(--vs-heading-section)] font-bold leading-tight text-white">
              {section.heading}
            </h2>
            <p className="mt-4 text-base leading-relaxed text-[var(--vs-dark-muted)] sm:text-lg">{section.copy}</p>
          </div>
        </div>
      </section>
    );
  }

  if (section.kind === "steps") {
    return (
      <section id={id} className="border-t border-[var(--vs-border)] py-[var(--vs-section)]">
        <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
          <h2 className="max-w-3xl font-heading text-[var(--vs-heading-section)] font-bold leading-tight text-[var(--vs-ink)]">
            {section.heading}
          </h2>
          {items.length > 1 ? (
            <ol className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {items.map((item, i) => (
                <li
                  key={i}
                  className="rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-6"
                >
                  <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[var(--vs-primary)] font-mono text-xs font-bold text-white">
                    {String(i + 1).padStart(2, "0")}
                  </span>
                  {item.title && (
                    <h3 className="mt-4 font-heading text-base font-bold text-[var(--vs-ink)]">{item.title}</h3>
                  )}
                  <p className="mt-2 text-sm leading-relaxed text-[var(--vs-text-secondary)]">{item.body}</p>
                </li>
              ))}
            </ol>
          ) : (
            <p className="mt-4 max-w-3xl text-base leading-relaxed text-[var(--vs-text-secondary)]">{section.copy}</p>
          )}
        </div>
      </section>
    );
  }

  if (section.kind === "faq") {
    return (
      <section id={id} className="border-t border-[var(--vs-border)] py-[var(--vs-section)]">
        <div className="mx-auto max-w-[960px] px-5 sm:px-8 lg:px-12">
          <h2 className="font-heading text-[var(--vs-heading-section)] font-bold leading-tight text-[var(--vs-ink)]">
            {section.heading}
          </h2>
          <div className="mt-8 space-y-3">
            {items.map((item, i) => (
              <details
                key={i}
                open={i === 0}
                className="group rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-5"
              >
                <summary className="cursor-pointer list-none font-heading text-base font-semibold text-[var(--vs-ink)]">
                  {item.title ?? `Question ${i + 1}`}
                </summary>
                <p className="mt-3 text-sm leading-relaxed text-[var(--vs-text-secondary)]">{item.body}</p>
              </details>
            ))}
          </div>
        </div>
      </section>
    );
  }

  if (section.kind === "grid" || section.kind === "cards" || section.kind === "checklist") {
    return (
      <section id={id} className="border-t border-[var(--vs-border)] py-[var(--vs-section)]">
        <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
          <h2 className="max-w-3xl font-heading text-[var(--vs-heading-section)] font-bold leading-tight text-[var(--vs-ink)]">
            {section.heading}
          </h2>
          {items.length > 1 ? (
            <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {items.map((item, i) => (
                <div
                  key={i}
                  className="rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-6"
                >
                  {section.kind === "checklist" && (
                    <CheckCircle2 className="mb-3 h-5 w-5 text-[var(--vs-primary)]" aria-hidden="true" />
                  )}
                  {item.title && (
                    <h3 className="font-heading text-base font-bold text-[var(--vs-ink)]">{item.title}</h3>
                  )}
                  <p className="mt-2 text-sm leading-relaxed text-[var(--vs-text-secondary)]">{item.body}</p>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-4 max-w-3xl text-base leading-relaxed text-[var(--vs-text-secondary)]">{section.copy}</p>
          )}
        </div>
      </section>
    );
  }

  // Default editorial / split / callout / docs section
  return (
    <section id={id} className="border-t border-[var(--vs-border)] py-[var(--vs-section)]">
      <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
        <div className="max-w-3xl">
          <h2 className="font-heading text-[var(--vs-heading-section)] font-bold leading-tight text-[var(--vs-ink)]">
            {section.heading}
          </h2>
          {items.length > 1 ? (
            <ul className="mt-6 space-y-3">
              {items.map((item, i) => (
                <li
                  key={i}
                  className="rounded-xl border border-[var(--vs-border)] bg-[var(--vs-surface)] p-4 text-sm leading-relaxed text-[var(--vs-text-secondary)]"
                >
                  {item.title && <strong className="text-[var(--vs-ink)]">{item.title}: </strong>}
                  {item.body}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-4 text-base leading-relaxed text-[var(--vs-text-secondary)]">{section.copy}</p>
          )}
        </div>
      </div>
    </section>
  );
}

export function PageRenderer({ spec }: { spec: PageSpec }) {
  const crumbs = getBreadcrumbs(spec);
  const breadcrumbJsonLd = crumbs.length > 1 ? buildBreadcrumbJsonLd(crumbs) : null;
  const articleJsonLd = spec.template === "article" ? buildArticleJsonLd(spec) : null;
  const childPages = spec.template === "hub" || spec.route === "/docs" || spec.route === "/trust" || spec.route === "/product"
    ? getPagesByPrefix(spec.route)
    : [];
  const capId = routeCapabilityId(spec.route);
  const cap = capId ? CAPABILITY_REGISTRY[capId] : null;
  const heroSection = spec.sections[0];
  const bodySections = spec.sections.slice(1);
  const isReadingLayout = spec.template === "docs" || spec.template === "legal" || spec.template === "article";

  return (
    <div>
      {breadcrumbJsonLd && (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(breadcrumbJsonLd).replace(/</g, "\\u003c") }}
        />
      )}
      {articleJsonLd && (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(articleJsonLd).replace(/</g, "\\u003c") }}
        />
      )}

      {/* Publication / legal draft disclosure banner */}
      {spec.publicationStatus === "draft_legal" && (
        <div className="border-b border-[var(--vs-warning)]/30 bg-[var(--vs-warning-bg)] px-5 py-3 text-xs font-medium text-[var(--vs-warning)]">
          <div className="mx-auto flex max-w-[1240px] items-center gap-2 sm:px-3 lg:px-7">
            <FileWarning className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              <strong>DRAFT — Pending legal counsel review.</strong> This document is marked <code className="font-mono">noindex</code> and is not an active legal agreement until approved by counsel and the operational owner.
            </span>
          </div>
        </div>
      )}

      {(spec.publicationStatus === "gated_p1" || spec.publicationStatus === "gated_p2") && (
        <div className="border-b border-[var(--vs-neutral)]/25 bg-[var(--vs-neutral-bg)] px-5 py-3 text-xs font-medium text-[var(--vs-neutral)]">
          <div className="mx-auto flex max-w-[1240px] items-center gap-2 sm:px-3 lg:px-7">
            <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              <strong>Preview ({spec.priority} gated):</strong> This page is marked <code className="font-mono">noindex</code> and omitted from public navigation until capability and benchmark gates pass.
            </span>
          </div>
        </div>
      )}

      {/* Hero */}
      <section className="py-12 sm:py-16 lg:py-20">
        <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
          {crumbs.length > 1 && (
            <nav aria-label="Breadcrumb" className="mb-6">
              <ol className="flex flex-wrap items-center gap-1.5 text-xs text-[var(--vs-text-secondary)]">
                {crumbs.map((c, idx) => (
                  <li key={c.href} className="inline-flex items-center gap-1.5">
                    {idx > 0 && <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />}
                    {idx === crumbs.length - 1 ? (
                      <span aria-current="page" className="font-semibold text-[var(--vs-ink)]">
                        {c.name}
                      </span>
                    ) : (
                      <Link href={c.href} className="hover:text-[var(--vs-ink)] hover:underline">
                        {c.name}
                      </Link>
                    )}
                  </li>
                ))}
              </ol>
            </nav>
          )}

          <div className={spec.heroAsset ? "grid items-center gap-10 lg:grid-cols-12" : "max-w-3xl"}>
            <div className={spec.heroAsset ? "lg:col-span-6" : ""}>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-[var(--vs-primary)]">
                  {spec.name}
                </span>
                {cap && (
                  <span className="rounded-full border border-[var(--vs-border)] bg-[var(--vs-surface)] px-2.5 py-0.5 text-xs font-medium text-[var(--vs-text-secondary)]">
                    {getCapabilityBadge(cap.status).label}
                  </span>
                )}
              </div>

              <h1 className="mt-3 font-heading text-[var(--vs-heading-hero)] font-bold leading-[1.08] tracking-tight text-[var(--vs-ink)]">
                {spec.h1}
              </h1>

              <p className="mt-5 max-w-[65ch] text-base leading-relaxed text-[var(--vs-text-secondary)] sm:text-lg">
                {heroSection?.copy || spec.desc}
              </p>

              {spec.template !== "form" && (
                <div className="mt-8 flex flex-wrap gap-3">
                  <Link
                    href={spec.primaryTarget}
                    className="inline-flex min-h-[48px] items-center gap-2 rounded-[var(--vs-radius-control)] bg-[var(--vs-primary)] px-6 py-3 text-sm font-semibold text-white transition-colors hover:bg-[var(--vs-primary-hover)]"
                  >
                    <span>{spec.primaryAction}</span>
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                  {spec.secondaryTarget && spec.secondaryTarget !== spec.primaryTarget && (
                    <Link
                      href={spec.secondaryTarget}
                      className="inline-flex min-h-[48px] items-center rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-surface)] px-6 py-3 text-sm font-semibold text-[var(--vs-ink)] transition-colors hover:bg-[var(--background-alt)]"
                    >
                      {getPageByRoute(spec.secondaryTarget)?.name ?? "Learn more"}
                    </Link>
                  )}
                </div>
              )}
            </div>

            {spec.heroAsset && (
              <div className="lg:col-span-6">
                <EvidenceProofPanel assetPath={spec.heroAsset} />
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Interactive template-specific primary surfaces */}
      {spec.route === "/demo" && (
        <section className="pb-16">
          <div className="mx-auto max-w-[780px] px-5 sm:px-8">
            <LeadForm kind="demo" />
          </div>
        </section>
      )}

      {spec.route === "/contact" && (
        <section className="pb-16">
          <div className="mx-auto max-w-[780px] px-5 sm:px-8">
            <LeadForm kind="contact" />
          </div>
        </section>
      )}

      {spec.route === "/pricing" && (
        <section className="pb-16">
          <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
            <LivePricingSection />
          </div>
        </section>
      )}

      {spec.route === "/status" && (
        <section className="pb-16">
          <div className="mx-auto max-w-[960px] px-5 sm:px-8">
            <LiveStatusSection />
          </div>
        </section>
      )}

      {spec.route === "/sample-report" && (
        <section className="pb-16">
          <div className="mx-auto max-w-[1120px] px-5 sm:px-8 lg:px-12">
            <SampleReportInteractive />
          </div>
        </section>
      )}

      {/* Hub child routes grid */}
      {childPages.length > 0 && (
        <section className="border-t border-[var(--vs-border)] py-14">
          <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
            <h2 className="font-heading text-2xl font-bold text-[var(--vs-ink)]">Explore {spec.name.toLowerCase()}</h2>
            <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {childPages.map((child) => (
                <Link
                  key={child.route}
                  href={child.route}
                  className="group flex flex-col justify-between rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-6 transition-colors hover:border-[var(--vs-primary)]/50"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="font-heading text-base font-bold text-[var(--vs-ink)] group-hover:text-[var(--vs-primary)]">
                        {child.name}
                      </h3>
                      {child.noindex && (
                        <span className="rounded-full bg-[var(--vs-neutral-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--vs-neutral)]">
                          {child.publicationStatus === "draft_legal" ? "Draft" : child.priority}
                        </span>
                      )}
                    </div>
                    <p className="mt-2 text-sm leading-relaxed text-[var(--vs-text-secondary)]">{child.desc}</p>
                  </div>
                  <span className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-[var(--vs-primary)]">
                    Open <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                </Link>
              ))}
            </div>
          </div>
        </section>
      )}

      {/* Reading layout with sticky TOC for docs, legal, and guide articles */}
      {isReadingLayout && bodySections.length > 0 ? (
        <section className="border-t border-[var(--vs-border)] py-14">
          <div className="mx-auto grid max-w-[1240px] gap-10 px-5 sm:px-8 lg:grid-cols-12 lg:px-12">
            <aside className="lg:col-span-3">
              <details open className="rounded-xl border border-[var(--vs-border)] bg-[var(--vs-surface)] p-4 lg:sticky lg:top-24">
                <summary className="cursor-pointer text-xs font-semibold uppercase tracking-wider text-[var(--vs-primary)]">
                  On this page
                </summary>
                <nav aria-label="Table of contents" className="mt-3">
                  <ul className="space-y-2 text-sm">
                    {bodySections.map((sec, idx) => (
                      <li key={idx}>
                        <a
                          href={`#${slugifyId(sec.heading, idx + 1)}`}
                          className="text-[var(--vs-text-secondary)] hover:text-[var(--vs-ink)] hover:underline"
                        >
                          {sec.heading}
                        </a>
                      </li>
                    ))}
                  </ul>
                </nav>
              </details>
            </aside>
            <div className="space-y-10 lg:col-span-9">
              {bodySections.map((sec, idx) => {
                const items = splitStructuredItems(sec.copy);
                return (
                  <article key={idx} id={slugifyId(sec.heading, idx + 1)} className="max-w-[760px]">
                    <h2 className="font-heading text-2xl font-bold text-[var(--vs-ink)]">{sec.heading}</h2>
                    {items.length > 1 ? (
                      <ul className="mt-4 space-y-3">
                        {items.map((it, j) => (
                          <li
                            key={j}
                            className="rounded-xl border border-[var(--vs-border)] bg-[var(--vs-surface)] p-4 text-sm leading-relaxed text-[var(--vs-text-secondary)]"
                          >
                            {it.title && <strong className="text-[var(--vs-ink)]">{it.title}: </strong>}
                            {it.body}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-3 text-base leading-relaxed text-[var(--vs-text-secondary)]">{sec.copy}</p>
                    )}
                  </article>
                );
              })}
            </div>
          </div>
        </section>
      ) : (
        bodySections.map((sec, idx) => <RenderSection key={idx} section={sec} index={idx + 1} spec={spec} />)
      )}

      {/* Related pages */}
      {spec.related.length > 0 && (
        <section className="border-t border-[var(--vs-border)] bg-[var(--background-alt)] py-14">
          <div className="mx-auto max-w-[1240px] px-5 sm:px-8 lg:px-12">
            <h2 className="font-heading text-xl font-bold text-[var(--vs-ink)]">Related pages</h2>
            <div className="mt-5 flex flex-wrap gap-3">
              {spec.related.map((relRoute) => {
                const target = getPageByRoute(relRoute);
                if (!target) return null;
                return (
                  <Link
                    key={relRoute}
                    href={relRoute}
                    className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-surface)] px-4 py-2 text-sm font-medium text-[var(--vs-ink)] hover:border-[var(--vs-primary)]/50"
                  >
                    <span>{target.name}</span>
                    <ArrowRight className="h-3.5 w-3.5 text-[var(--vs-primary)]" aria-hidden="true" />
                  </Link>
                );
              })}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
