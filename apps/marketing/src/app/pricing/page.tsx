import type { Metadata } from "next";
import { Section, Card, CheckIcon, PrimaryButton, SecondaryButton } from "@/components/ui";
import { EditorialPageHero, FAQBand, ClosingCTABanner } from "@/components/PageBlocks";
import { GsapScrambleBadge, GsapTelemetrySignal } from "@/components/GsapMotion";
import { InteractivePricingEstimator } from "@/components/InteractivePricingEstimator";
import { INSTALL_URL, CONTACT_EMAIL, API_BASE_URL } from "@/lib/config";
import { BorderBeam } from "@/components/magicui/border-beam";
import { RevealGroup, RevealItem } from "@/components/Reveal";

export const metadata: Metadata = {
  title: "Pricing — VeriSprint",
  description: "Transparent per-developer pricing: a free 30-day trial for one repo, Team and Growth tiers starting around $12–35/developer/month, custom Agency and Enterprise tiers.",
};

type LivePlan = { tier: string; price_usd: number; billing_interval: string };

async function getLivePlans(): Promise<Record<string, LivePlan>> {
  try {
    const res = await fetch(`${API_BASE_URL}/pricing-plans`, { next: { revalidate: 300 } });
    if (!res.ok) return {};
    const plans: LivePlan[] = await res.json();
    return Object.fromEntries(plans.map((p) => [p.tier, p]));
  } catch {
    // API unreachable at build/request time — fall back to the static
    // ranges below rather than breaking the page.
    return {};
  }
}

type Tier = {
  key: string;
  name: string;
  fallbackPrice: string;
  fallbackNote?: string;
  description: string;
  fallbackCta: { label: string; href: string };
  highlighted?: boolean;
  features: string[];
};

const TIERS: Tier[] = [
  {
    key: "free",
    name: "Free",
    fallbackPrice: "$0",
    fallbackNote: "30-day trial — no card required",
    description: "One repo, the core Evidence Ledger and Confidence Score pipeline — free for 30 days, no card required.",
    fallbackCta: { label: "Connect a repo", href: INSTALL_URL },
    features: [
      "1 connected repo",
      "Evidence Ledger + Confidence Scores",
      "Claimed vs. shipped reconciliation",
      "Auto-drafted standups",
      "Client Proof-of-Work Portal",
    ],
  },
  {
    key: "team",
    name: "Team",
    fallbackPrice: "$12–20",
    fallbackNote: "per developer / month",
    description: "For a single team shipping across a few repos.",
    fallbackCta: { label: "Contact us", href: `mailto:${CONTACT_EMAIL}?subject=VeriSprint Team plan` },
    features: ["Everything in Free", "Multiple repos", "Sprint rollups & burndown", "Historical accuracy", "Slack digests", "DORA metrics panel"],
  },
  {
    key: "growth",
    name: "Growth",
    fallbackPrice: "$25–35",
    fallbackNote: "per developer / month",
    description: "For teams that need multi-repo intelligence and deeper reporting.",
    fallbackCta: { label: "Contact us", href: `mailto:${CONTACT_EMAIL}?subject=VeriSprint Growth plan` },
    highlighted: true,
    features: [
      "Everything in Team",
      "Multi-repo intelligence",
      "Investor updates",
      "Risk Radar & Delivery Forecast",
      "Investment Allocation",
      "Anomaly check-in nudges",
    ],
  },
  {
    key: "agency",
    name: "Agency",
    fallbackPrice: "Custom",
    fallbackNote: "Add-on to Growth",
    description: "For agencies delivering work to external clients.",
    fallbackCta: { label: "Contact us", href: `mailto:${CONTACT_EMAIL}?subject=VeriSprint Agency plan` },
    features: ["Everything in Growth", "White-labeled Client Portal", "Onboarding doc generator", "Priority support"],
  },
  {
    key: "enterprise",
    name: "Enterprise",
    fallbackPrice: "Custom",
    fallbackNote: "Sales-assisted onboarding",
    description: "SSO, on-prem/private LLM, and a dedicated setup — provisioned directly, not through self-serve checkout.",
    fallbackCta: { label: "Talk to sales", href: `mailto:${CONTACT_EMAIL}?subject=VeriSprint Enterprise` },
    features: ["Everything in Agency", "SSO (OIDC) + SCIM provisioning", "Private or on-prem LLM option", "Compliance audit trail", "Cost Capitalization reporting"],
  },
];

export default async function PricingPage() {
  const livePlans = await getLivePlans();
  const anyLive = Object.keys(livePlans).length > 0;

  return (
    <>
      <EditorialPageHero
        eyebrow="Simple Per-Developer Plans"
        title="Start free. Upgrade when you need"
        accentText="more repos or reporting."
        subtitle={
          anyLive
            ? "Every workspace gets a free 30-day trial, no credit card required. Team and Growth are self-serve — connect a repo, then subscribe from Settings whenever you're ready."
            : "Every workspace gets a free 30-day trial, no credit card required. We're in early access, so paid tiers are confirmed directly with our team at launch — the ranges below are our stated pricing direction, not a placeholder."
        }
        media={{
          src: "/images/reporting-portal-visual.svg",
          alt: "Stacked verified report folio sheets held with a mineral-teal clasp and proof seal",
          caption: "30-Day Free Trial • No Card Required",
        }}
        stat={{
          eyebrow: "Free Trial Included",
          value: "2 Days • $0",
          note: "Full Verification Engine, Claimed vs. Shipped, standup drafts, and Client Portal on 1 repo — no credit card required.",
        }}
        primaryCta={{ label: "Start 30-Day Free Trial", href: INSTALL_URL }}
        secondaryCta={{ label: "View Plan Tiers ↓", href: "#plans" }}
      />
      <Section id="plans" className="bg-[var(--background)]">
        <RevealGroup className="mx-auto max-w-7xl grid gap-6 lg:grid-cols-5">
          {TIERS.map((tier) => {
            const live = livePlans[tier.key];
            const price = live ? `$${live.price_usd}` : tier.fallbackPrice;
            const priceNote = live ? `per ${live.billing_interval}` : tier.fallbackNote;
            // Self-serve only kicks in once a Super Admin has actually set a
            // live price for this tier (see the Operator Console's Pricing
            // panel) — until then the original "talk to us" CTA stays put,
            // so this page never claims a checkout flow that isn't real yet.
            const cta = live && (tier.key === "team" || tier.key === "growth")
              ? { label: "Connect a repo, then subscribe", href: INSTALL_URL }
              : tier.fallbackCta;

            return (
              <RevealItem key={tier.key}>
                <Card className={`relative flex flex-col h-full transition-all ${tier.highlighted ? "ring-2 ring-[#014251] shadow-[0_20px_50px_-14px_rgba(1,66,81,0.22)] -translate-y-2" : ""}`}>
                  {tier.highlighted && (
                    <>
                      <BorderBeam size={250} duration={12} delay={9} colorFrom="#014251" colorTo="#0d9488" />
                      <div className="absolute top-0 left-1/2 -translate-x-1/2 -translate-y-1/2 px-3 py-1 bg-[#014251] text-white text-xs font-bold uppercase tracking-wider font-mono rounded-full shadow-sm whitespace-nowrap z-10">
                        Most Popular
                      </div>
                    </>
                  )}
                  <div className="mb-6 border-b border-[var(--line)] pb-6">
                    <h3 className="text-xl font-bold text-[var(--foreground)]">{tier.name}</h3>
                    <div className="mt-4 flex items-baseline gap-1">
                      <p className="text-4xl font-extrabold text-[var(--foreground)] tracking-tight">
                        <GsapScrambleBadge text={price} />
                      </p>
                    </div>
                    {priceNote && <p className="mt-2 text-xs font-medium text-[var(--text-dim)] uppercase tracking-wider font-mono">{priceNote}</p>}
                    <p className="mt-4 text-sm text-[var(--text-muted)] leading-relaxed">{tier.description}</p>
                  </div>
                  <ul className="flex-1 space-y-3 mb-8">
                    {tier.features.map((f) => (
                      <li key={f} className="flex gap-3 text-sm text-[var(--text-muted)]">
                        <span className="flex-shrink-0 text-[#0f766e]"><CheckIcon /></span>
                        <span className="leading-relaxed">{f}</span>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-auto">
                    {tier.highlighted ? (
                      <PrimaryButton href={cta.href} className="w-full justify-center">{cta.label}</PrimaryButton>
                    ) : (
                      <SecondaryButton href={cta.href} className="w-full justify-center border-[var(--line)]">{cta.label}</SecondaryButton>
                    )}
                  </div>
                </Card>
              </RevealItem>
            );
          })}
        </RevealGroup>

        <div className="mx-auto max-w-6xl mt-14">
          <InteractivePricingEstimator
            teamPriceOverride={livePlans.team?.price_usd}
            growthPriceOverride={livePlans.growth?.price_usd}
          />
        </div>

        <div className="mx-auto max-w-6xl mt-12">
          <GsapTelemetrySignal
            title="Self-Serve Rollout Track"
            caption="From Free Trial to Production Workspace"
            stages={[
              { code: "01 TRIAL", label: "Connect 1 Repo Free", detail: "Full Verification Engine & Confidence Scores free for 30 days." },
              { code: "02 INVITE", label: "Role-Based Seats", detail: "Client Portal recipients are always free and never count as seats." },
              { code: "03 BILLING", label: "Stripe or Paystack", detail: "Self-serve upgrade from Workspace Settings whenever you're ready." },
              { code: "04 SCALE", label: "Enterprise Options", detail: "OIDC SSO, SCIM provisioning, and private VPC inference." },
            ]}
          />
        </div>
      </Section>

      <FAQBand
        eyebrow="Pricing FAQ"
        title="Before you talk to us"
        variant="sky"
        items={[
          {
            question: "What counts as a \"developer\" seat?",
            answer: "Anyone with a Developer, Manager, or Workspace Admin role in a workspace. The read-only Client Portal role — used for external clients checking a proof-of-work link — is never counted as a seat.",
          },
          {
            question: "How long does the Free trial last?",
            answer: "30 days from the moment you connect a repo — no credit card required to start. That's enough to see a real Evidence Ledger and Confidence Score on your own commits. After the trial, pick Team or Growth from Settings → Plan & Billing to keep going.",
          },
          {
            question: "Do Phase 2/3 features cost extra on top of a tier?",
            answer: "No — every feature listed under a tier is included at that tier's price once your workspace is provisioned. There's no separate metered add-on pricing beyond the named tiers above (Agency and Enterprise are the exception, priced as their own add-ons).",
          },
          {
            question: "How does self-serve billing work?",
            answer: "Connect a repo first (that's what creates your workspace), then subscribe from Settings → Plan & Billing whenever you're ready. You can pay by card via Stripe, or via Paystack if your business is based somewhere Stripe doesn't support payouts to.",
          },
          {
            question: "Is there a discount for annual billing?",
            answer: "Not decided yet publicly — ask when you reach out and we'll tell you where that stands.",
          },
        ]}
      />

      <ClosingCTABanner
        title="Questions about"
        accentText="a plan?"
        subtitle={`Email ${CONTACT_EMAIL} or connect a repo to explore the full Evidence Ledger free for 30 days.`}
        primaryCta={{ label: "Connect a repo, free", href: INSTALL_URL }}
        secondaryCta={{ label: "Talk to our team", href: "/contact" }}
      />
    </>
  );
}
