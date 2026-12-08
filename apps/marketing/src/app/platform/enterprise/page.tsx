import type { Metadata } from "next";
import { Section } from "@/components/ui";
import {
  ClosingCTABanner,
  EditorialPageHero,
  FAQBand,
  FeatureGridSection,
  SectionHeader,
} from "@/components/PageBlocks";
import { GsapCascadeGrid, GsapScrambleBadge, GsapTelemetrySignal } from "@/components/GsapMotion";
import { PlatformSubNav, PlatformPagination } from "@/components/PlatformNav";
import { getProduct } from "@/lib/products";
import {
  ServerCog,
  Database,
  Cpu,
} from "lucide-react";

export const metadata: Metadata = {
  title: "Enterprise & Compliance — VeriSprint Platform",
  description:
    "Enterprise SSO/SCIM, exportable audit logging, 5-role RBAC, and private on-premise LLM execution on your own VPC infrastructure. SOC 2 certification is a roadmap item, not yet held.",
};

const AUDIT_LOG_SAMPLES = [
  {
    timestamp: "2026-10-11 07:14:22 UTC",
    actor: "sarah.connor@acme.com",
    role: "OrgAdmin",
    action: "export.cost_capitalization_q3",
    ip: "198.51.100.42",
  },
  {
    timestamp: "2026-10-11 06:42:01 UTC",
    actor: "system.scim_sync",
    role: "SCIM Daemon",
    action: "user.provision_squad_membership",
    ip: "okta.internal.gateway",
  },
  {
    timestamp: "2026-10-11 05:12:18 UTC",
    actor: "alex.chen@acme.com",
    role: "EngManager",
    action: "feature_flag.enable_dora_panel",
    ip: "198.51.100.88",
  },
];

const RBAC_ROLES = [
  {
    role: "Super-Admin",
    scope: "Workspace owner",
    permissions: "Billing, enterprise SSO/SCIM, full audit export, private LLM gateway config, role assignment.",
  },
  {
    role: "Org Admin",
    scope: "Engineering Director / VP",
    permissions: "Enable/disable feature flags, configure teams and multi-repo services, set capitalization rates.",
  },
  {
    role: "Engineering Manager",
    scope: "Squad Lead / EM",
    permissions: "View squad DORA metrics, manage living working agreements, receive blocker nudges.",
  },
  {
    role: "Developer",
    scope: "Individual Contributor",
    permissions: "Review and post auto-drafted standups, inspect own ticket Evidence Ledgers, query AI Repo Chat.",
  },
  {
    role: "Auditor",
    scope: "Read-only external auditor",
    permissions: "Export timestamped R&D capitalization summaries and audit logs; zero source access.",
  },
];

export default function EnterpriseCompliancePage() {
  const product = getProduct("enterprise")!;

  return (
    <>
      <PlatformSubNav />

      <EditorialPageHero
        eyebrow="Product 6 of 6 — Enterprise Security & Compliance"
        title="Enterprise &"
        accentText="Compliance"
        subtitle="What security reviews and regulated enterprise customers demand — SSO, SCIM 2.0 provisioning, exportable audit trails, and private on-premise LLMs on infrastructure you control."
        media={{
          src: "/images/security-vault-visual.svg",
          alt: "Brushed aluminum shield rings framing a mineral-teal tenant-isolated vault core",
          caption: "Tenant Isolation Vault",
        }}
        stat={{
          eyebrow: "Code Privacy Commitment",
          value: "0 Bytes",
          note: "Of your code is ever retained or used to train any third-party artificial intelligence model.",
        }}
        primaryCta={{ label: "Talk to Enterprise Security", href: "/contact" }}
        secondaryCta={{ label: "Review Private LLM Architecture ↓", href: "#private-llm" }}
      />

      {/* Private On-Prem LLM Architecture */}
      <Section variant="sky" id="private-llm" className="border-b border-[var(--line)]">
        <SectionHeader
          eyebrow="Air-Gapped & Private"
          title="Private / On-Premise LLM Inference"
          subtitle="For defense, healthcare, and financial services customers who cannot send diffs to external cloud APIs: run the entire VeriSprint analysis pipeline against self-hosted models in your own VPC."
        />

        <div className="mx-auto max-w-5xl mb-8">
          <GsapTelemetrySignal
            title="Private VPC Inference Topology"
            caption="Zero External Model Egress"
            stages={[
              { code: "01 INGEST", label: "Signed Webhook", detail: "Tenant-scoped GitHub App event validated in your VPC." },
              { code: "02 QUEUE", label: "Isolated Worker", detail: "Scoped Postgres + Redis job bound to workspace tenant ID." },
              { code: "03 MODEL", label: "Local vLLM / Ollama", detail: "OpenAI-compatible endpoint runs inside your firewall." },
              { code: "04 AUDIT", label: "Immutable Log", detail: "Exportable CSV trail records every config & role event." },
            ]}
          />
        </div>

        <div className="mx-auto max-w-5xl obsidian-panel rounded-2xl p-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-6 border-b border-[var(--line)] gap-4">
            <div>
              <span className="text-xs font-mono text-[var(--text-dim)] uppercase">Private Gateway Integration</span>
              <h3 className="text-xl font-bold text-[var(--foreground)] mt-1">OpenAI-Compatible Internal Endpoints</h3>
            </div>
            <div className="flex items-center gap-2">
              <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-3 py-1 text-xs font-mono font-bold">
                Zero Data Egress Mode
              </span>
            </div>
          </div>

          <div className="mt-6 grid gap-6 md:grid-cols-3">
            <div className="rounded-xl border border-[var(--line)] bg-[var(--background)]/60 p-5">
              <div className="h-9 w-9 rounded-lg bg-brand/10 text-[#014251] flex items-center justify-center mb-3">
                <ServerCog className="h-5 w-5" />
              </div>
              <h4 className="text-sm font-bold text-[var(--foreground)]">vLLM &amp; Ollama</h4>
              <p className="text-xs text-[var(--text-muted)] mt-1.5 leading-relaxed">
                Point VeriSprint directly at your internal vLLM cluster or Ollama instance running open weights (Llama 3, Qwen, DeepSeek).
              </p>
            </div>

            <div className="rounded-xl border border-[var(--line)] bg-[var(--background)]/60 p-5">
              <div className="h-9 w-9 rounded-lg bg-sky-50 text-sky-700 flex items-center justify-center mb-3">
                <Database className="h-5 w-5" />
              </div>
              <h4 className="text-sm font-bold text-[var(--foreground)]">Azure OpenAI Private Link</h4>
              <p className="text-xs text-[var(--text-muted)] mt-1.5 leading-relaxed">
                Connect via internal VNet / VPC peering with zero public internet routing.
              </p>
            </div>

            <div className="rounded-xl border border-[var(--line)] bg-[var(--background)]/60 p-5">
              <div className="h-9 w-9 rounded-lg bg-indigo-50 text-indigo-700 flex items-center justify-center mb-3">
                <Cpu className="h-5 w-5" />
              </div>
              <h4 className="text-sm font-bold text-[var(--foreground)]">Private Inference, Local Data</h4>
              <p className="text-xs text-[var(--text-muted)] mt-1.5 leading-relaxed">
                Diffs, evidence, and embeddings stay in your Postgres cluster; analysis can run against your self-hosted models with zero third-party calls.
              </p>
            </div>
          </div>
        </div>
      </Section>

      {/* Exportable Audit Log */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <SectionHeader
          eyebrow="Regulatory Audit Trail"
          title="Exportable"
          accentText="Audit Logs"
          subtitle="Every privileged action — report exports, feature flag toggles, role assignments, and SCIM synchronization — is recorded with actor identity and timestamp, and exportable on demand."
        />

        <div className="mx-auto max-w-5xl obsidian-panel rounded-2xl p-6 md:p-8">
          <div className="flex items-center justify-between pb-4 border-b border-[var(--line)] text-xs font-mono text-[var(--text-dim)]">
            <span>Live Security Audit Feed</span>
            <span className="text-brand">SOC 2: roadmap item — not yet certified</span>
          </div>

          <GsapCascadeGrid className="mt-4 space-y-3 font-mono text-xs">
            {AUDIT_LOG_SAMPLES.map((log) => (
              <div
                key={log.timestamp}
                className="rounded-xl border border-[var(--line)] bg-[var(--background)]/70 p-4 hover:border-brand/30 transition-all flex flex-col md:flex-row md:items-center justify-between gap-3"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-[#014251] font-bold">{log.action}</span>
                    <span className="rounded bg-[#fafafc] px-1.5 py-0.5 text-[10px] text-[var(--text-dim)]">
                      {log.role}
                    </span>
                  </div>
                  <div className="text-[var(--text-muted)] mt-1">
                    Actor: {log.actor} | IP: {log.ip}
                  </div>
                </div>

                <div className="text-right text-[11px] text-[var(--text-dim)] shrink-0">
                  <GsapScrambleBadge text={log.timestamp} />
                </div>
              </div>
            ))}
          </GsapCascadeGrid>

          <div className="mt-6 pt-4 border-t border-[var(--line)] flex items-center justify-between text-xs text-[var(--text-dim)]">
            <span>Exportable on demand via REST API or one-click CSV download for compliance reviews.</span>
            <span className="text-[#014251] font-mono font-semibold">Deleted on request; automated retention controls rolling out</span>
          </div>
        </div>
      </Section>

      {/* RBAC 5-Role Matrix */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <SectionHeader
          eyebrow="Access Control"
          title="5-Role Role-Based"
          accentText="Access Control (RBAC)"
          subtitle="Granular permissions that map naturally to your engineering hierarchy and external audit requirements."
        />

        <GsapCascadeGrid className="mx-auto max-w-5xl space-y-4">
          {RBAC_ROLES.map((r) => (
            <div
              key={r.role}
              className="obsidian-panel rounded-2xl p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
            >
              <div className="sm:w-1/3">
                <h4 className="text-base font-bold text-[var(--foreground)]">{r.role}</h4>
                <span className="text-xs font-mono text-brand">{r.scope}</span>
              </div>
              <div className="sm:w-2/3 text-xs text-[var(--text-muted)] leading-relaxed">
                {r.permissions}
              </div>
            </div>
          ))}
        </GsapCascadeGrid>
      </Section>

      <FeatureGridSection
        title="Everything in Enterprise & Compliance"
        features={product.features}
        variant="default"
        columns={2}
      />

      <FAQBand
        title="About Enterprise & Compliance"
        variant="sky"
        items={[
          {
            question: "Which identity providers are supported for SSO and SCIM?",
            answer:
              "VeriSprint supports OIDC single sign-on with Okta, Microsoft Entra ID (Azure AD), Google Workspace, OneLogin, and PingIdentity, with automated user provisioning via SCIM 2.0. SAML 2.0 is not yet implemented.",
          },
          {
            question: "Do you offer custom BAA or DPA agreements?",
            answer:
              "Enterprise plans include custom Data Processing Agreements (DPAs) with Standard Contractual Clauses (SCCs). We don't yet hold formal certifications like SOC 2 — it's a roadmap item — so instead of certification claims we document plainly what the architecture does today.",
          },
          {
            question: "Can we keep code from ever leaving our infrastructure?",
            answer:
              "Yes. You can point the entire analysis pipeline at self-hosted, OpenAI-compatible models (vLLM, Ollama, LM Studio) so diffs and evidence stay on infrastructure you control, and we'll walk through hosting and data-flow options for your environment in a security review.",
          },
        ]}
      />

      <PlatformPagination currentSlug="enterprise" />

      <ClosingCTABanner
        title="Schedule an Enterprise"
        accentText="Security Review"
        subtitle="Speak with our engineering leadership and review our architectural trust documentation."
        primaryCta={{ label: "Contact Enterprise Sales", href: "/contact" }}
        secondaryCta={{ label: "View Security & Trust Center", href: "/security" }}
      />
    </>
  );
}
