import type { Metadata } from "next";
import { Section } from "@/components/ui";
import { EditorialPageHero, ClosingCTABanner } from "@/components/PageBlocks";
import { CONTACT_EMAIL, INSTALL_URL } from "@/lib/config";
import { MagicCard } from "@/components/magicui/magic-card";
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
        <Reveal>
          <MagicCard className="mx-auto max-w-3xl flex flex-col h-full text-lg leading-relaxed text-[var(--text-muted)]">
            <h3 className="text-2xl font-bold text-[var(--foreground)] mb-4">The Trust Gap</h3>
            <p>
              Status meetings ask engineers to reconstruct, from memory, what they did — and ask managers to take that
              reconstruction on faith. Meanwhile the actual record of what happened already exists: it&apos;s sitting in
              git. VeriSprint reads that record instead of asking anyone to summarize it twice.
            </p>

            <h3 className="text-2xl font-bold text-[var(--foreground)] mt-10 mb-4">Why Now?</h3>
            <p>
              Large Language Models (LLMs) have only recently become fast, cheap, and accurate enough to reliably reason about code diffs in their full file context. Most legacy tools either summarize surface-level commit messages or report abstract metrics (cycle time, DORA) without actually judging whether the work is functionally real. That gap — contextual, code-grounded verification — is finally solvable.
            </p>

            <h3 className="text-2xl font-bold text-[var(--foreground)] mt-10 mb-4">Operational Maturity</h3>
            <p>
              VeriSprint is built for production from day one. We operate with strict tenant isolation, role-based access control (RBAC), and a dedicated platform control plane to monitor LLM queue latency, webhook delivery health, and system uptime across all workspaces. We don&apos;t just build a demo; we run a highly observable infrastructure you can trust with your engineering data.
            </p>

            <p className="mt-10 border-t border-[var(--line)] pt-10 text-[var(--text-muted)]">
              We&apos;re early — a small, independent project rather than a large company, and still adding the Phase 2
              and Phase 3 features on our roadmap. If a page here ever claims a capability that doesn&apos;t
              work as described, we&apos;d genuinely like to hear about it.
            </p>
            <div className="mt-10 rounded-2xl bg-[#fafafc] p-6 border border-[var(--line)] text-center">
              <p className="text-sm font-semibold text-[var(--text-dim)] uppercase tracking-wider font-mono">Get in touch</p>
              <a href={`mailto:${CONTACT_EMAIL}`} className="mt-2 block text-xl font-bold text-[#014251] hover:underline">
                {CONTACT_EMAIL}
              </a>
            </div>
          </MagicCard>
        </Reveal>
      </Section>

      <ClosingCTABanner
        title="Try it on a real"
        accentText="repository"
        subtitle="Free 2-day trial on any GitHub repo with no credit card required."
        primaryCta={{ label: "Connect GitHub repo", href: INSTALL_URL }}
        secondaryCta={{ label: "Read how it works", href: "/how-it-works" }}
      />
    </>
  );
}
