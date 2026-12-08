import type { Metadata } from "next";
import { Section } from "@/components/ui";
import { EditorialPageHero } from "@/components/PageBlocks";
import { GsapTelemetrySignal } from "@/components/GsapMotion";
import { CONTACT_EMAIL, INSTALL_URL } from "@/lib/config";
import { MagicCard } from "@/components/magicui/magic-card";
import { Reveal, RevealGroup, RevealItem } from "@/components/Reveal";
import { cardAccent } from "@/lib/palette";
import { Eye, Building2, ShieldCheck, ScrollText, ServerCog, KeyRound } from "lucide-react";

export const metadata: Metadata = { title: "Security & Trust — VeriSprint" };

const PRINCIPLES = [
  {
    icon: Eye,
    title: "Scoped access, read by default",
    body: "Ingestion uses only read permissions: Contents (read), Metadata (read), and Pull requests (read) — so analysis can never push code, merge a PR, or change a repo setting. The App also requests Pull requests and Issues write scopes, used exclusively by its optional PR workflow automation (auto-labeling, documentation review comments).",
  },
  {
    icon: Building2,
    title: "Multi-tenant isolation, enforced server-side",
    body: "Every workspace is a hard tenant boundary. Every API request carries a signed JWT with the caller's workspace embedded, and every query is scoped to it — checked in code on every request, not assumed from the UI.",
  },
  {
    icon: ShieldCheck,
    title: "Role-based access control",
    body: "Five strict roles — Super Admin (internal operations), Workspace Admin, Manager, Developer, and a read-only Client Portal role — each with least-privilege access. Role and permission changes are themselves audit-logged.",
  },
  {
    icon: ScrollText,
    title: "Exportable audit trail",
    body: "Role changes, billing changes, integration connect/disconnect, and data exports are logged with before/after state and exportable to CSV for your own compliance review.",
  },
  {
    icon: ServerCog,
    title: "Bring your own LLM",
    body: "By default, diff analysis runs through the Claude API. If your policy doesn't allow sending code to a third-party API at all, point VeriSprint at a self-hosted, OpenAI-compatible model server instead — the same analysis pipeline, on infrastructure you control.",
  },
  {
    icon: KeyRound,
    title: "Enterprise SSO",
    body: "OIDC-based single sign-on for Enterprise workspaces, as an alternative to GitHub OAuth or email/password.",
  },
];

export default function SecurityPage() {
  return (
    <>
      <EditorialPageHero
        eyebrow="Security & Trust"
        title="Built to be trusted"
        accentText="with your commit history."
        subtitle="We're an early-access product and don't yet hold formal certifications like SOC 2 — here's exactly what the architecture does today, plainly stated."
        primaryCta={{ label: "Ask a security question", href: `mailto:${CONTACT_EMAIL}` }}
        secondaryCta={{ label: "Install read-only app", href: INSTALL_URL }}
        media={{
          src: "/images/security-vault-visual.svg",
          alt: "Concentric zero-trust rings and brushed aluminum vault surrounding a mineral-teal tenant boundary",
          caption: "Scoped Read-Only Architecture",
        }}
        stat={{
          eyebrow: "Default Scopes",
          value: "Read-Only Ingestion",
          note: "Analysis cannot push code, merge pull requests, or modify repository settings.",
        }}
      />
      <Section>
        <div className="mx-auto max-w-5xl mb-12">
          <GsapTelemetrySignal
            title="Zero-Trust Ingestion Perimeter"
            caption="Least-Privilege Architecture"
            stages={[
              { code: "01 SCOPES", label: "Read-Only Ingestion", detail: "Contents & PRs read-only — cannot push code or alter branch settings." },
              { code: "02 JWT", label: "Hard Tenant Boundary", detail: "Signed JWT scopes every Postgres & vector query server-side." },
              { code: "03 RBAC", label: "5-Role Access Matrix", detail: "Strict least privilege with CSV-exportable audit logs." },
              { code: "04 MODEL", label: "Self-Host Option", detail: "Optional OpenAI-compatible vLLM/Ollama routing in your VPC." },
            ]}
          />
        </div>
        <RevealGroup className="mx-auto max-w-5xl grid gap-6 sm:grid-cols-2">
          {PRINCIPLES.map((p, i) => {
            const accent = cardAccent(i);
            return (
              <RevealItem key={p.title}>
                <MagicCard className="flex h-full flex-col">
                  <div className={`w-12 h-12 rounded-lg ${accent.bg} border border-[#e7e9f0] flex items-center justify-center mb-5 ${accent.text}`}>
                    <p.icon className="h-6 w-6" strokeWidth={2} />
                  </div>
                  <h3 className="text-lg font-bold text-[var(--foreground)] mb-2">{p.title}</h3>
                  <p className="text-sm text-[var(--text-muted)] leading-relaxed">{p.body}</p>
                </MagicCard>
              </RevealItem>
            );
          })}
        </RevealGroup>
      </Section>
      <Section variant="sky" className="border-t border-[var(--line)]">
        <Reveal className="mx-auto max-w-2xl text-center">
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight">Have a security question?</h2>
          <p className="mt-4 text-[var(--text-muted)] text-lg">
            Reach our team directly at{" "}
            <a href={`mailto:${CONTACT_EMAIL}`} className="font-medium text-brand hover:text-brand transition-colors">
              {CONTACT_EMAIL}
            </a>
            .
          </p>
        </Reveal>
      </Section>
    </>
  );
}
