import type { Metadata } from "next";
import { Section } from "@/components/ui";
import { EditorialPageHero, ClosingCTABanner } from "@/components/PageBlocks";
import { PipelineTimeline } from "@/components/PipelineTimeline";
import { GsapScrambleBadge } from "@/components/GsapMotion";
import { CONTACT_EMAIL, INSTALL_URL } from "@/lib/config";
import { Reveal } from "@/components/Reveal";

export const metadata: Metadata = { title: "About — VeriSprint" };

export default function AboutPage() {
  return (
    <>
      <EditorialPageHero
        eyebrow="Independent & Early-Access"
        title="Why VeriSprint"
        accentText="exists"
        subtitle="The story behind building a new way to measure engineering work without the overhead."
        primaryCta={{ label: "Connect a repo, free", href: INSTALL_URL }}
        secondaryCta={{ label: "Talk to us", href: "/contact" }}
        media={{
          src: "/images/hero-evidence-sculpture.jpg",
          alt: "Precision frosted glass prisms and mineral-teal block representing evidence-grounded engineering",
          caption: "Code Truth Over Status Reconstruction",
        }}
        stat={{
          eyebrow: "Built for Engineering Reality",
          value: "Evidence > Guesswork",
          note: "Replacing performative sprint points and manual standups with verified code facts.",
        }}
      />
      <Section>
        <div className="mx-auto max-w-3xl">
          <PipelineTimeline
            steps={[
              {
                title: "The Trust Gap",
                body: "Status meetings ask engineers to reconstruct, from memory, what they did — and ask managers to take that reconstruction on faith. Meanwhile the actual record of what happened already exists: it's sitting in git. VeriSprint reads that record instead of asking anyone to summarize it twice.",
              },
              {
                title: "Why Now?",
                body: "Large Language Models (LLMs) have only recently become fast, cheap, and accurate enough to reliably reason about code diffs in their full file context. Most legacy tools either summarize surface-level commit messages or report abstract metrics (cycle time, DORA) without actually judging whether the work is functionally real. That gap — contextual, code-grounded verification — is finally solvable.",
              },
              {
                title: "Operational Maturity",
                body: "VeriSprint is built for production from day one. We operate with strict tenant isolation, role-based access control (RBAC), and a dedicated platform control plane to monitor LLM queue latency, webhook delivery health, and system uptime across all workspaces. We don't just build a demo; we run a highly observable infrastructure you can trust with your engineering data.",
              },
              {
                title: "Independent & Transparent",
                body: "We're early — a small, independent project rather than a large company, and still adding the Phase 2 and Phase 3 features on our roadmap. If a page here ever claims a capability that doesn't work as described, we'd genuinely like to hear about it.",
              },
            ]}
          />

          <Reveal className="mt-12 rounded-2xl bg-white p-6 border border-[var(--line)] text-center studio-card">
            <p className="text-xs font-semibold text-[var(--text-dim)] uppercase tracking-wider font-mono">
              <GsapScrambleBadge text="Get in touch" />
            </p>
            <a href={`mailto:${CONTACT_EMAIL}`} className="mt-2 block text-xl font-bold text-[#014251] hover:underline">
              {CONTACT_EMAIL}
            </a>
          </Reveal>
        </div>
      </Section>

      <ClosingCTABanner
        title="Try it on a real"
        accentText="repository"
        subtitle="Free 30-day trial on any GitHub repo with no credit card required."
        primaryCta={{ label: "Connect GitHub repo", href: INSTALL_URL }}
        secondaryCta={{ label: "Read how it works", href: "/how-it-works" }}
      />
    </>
  );
}
