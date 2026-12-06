"use client";

import { forwardRef, useRef } from "react";
import { AnimatedBeam } from "@/components/magicui/animated-beam";
import { GitBranch, MessageCircle, Ticket, Siren, CreditCard } from "lucide-react";

const Node = forwardRef<HTMLDivElement, { children: React.ReactNode; className?: string }>(function Node(
  { children, className = "" },
  ref,
) {
  return (
    <div
      ref={ref}
      className={`z-10 flex items-center justify-center rounded-full border border-[var(--line)] bg-white shadow-sm ${className}`}
    >
      {children}
    </div>
  );
});

/**
 * A real Animated Beam diagram (Magic UI) — GitHub feeding VeriSprint's
 * analysis engine, which fans out to where the results actually go: Slack
 * digests, ticket sync (Jira/Linear), drift & risk alerts, and Stripe
 * billing. Generic icons + text labels rather than recreated brand marks —
 * this shows the real data flow honestly without implying an official
 * partnership with any of them.
 */
export function IntegrationBeams() {
  const containerRef = useRef<HTMLDivElement>(null);
  const githubRef = useRef<HTMLDivElement>(null);
  const centerRef = useRef<HTMLDivElement>(null);
  const slackRef = useRef<HTMLDivElement>(null);
  const ticketRef = useRef<HTMLDivElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);
  const billingRef = useRef<HTMLDivElement>(null);

  return (
    <div ref={containerRef} className="relative mx-auto flex h-[340px] w-full max-w-3xl items-center justify-between px-4">
      <div className="flex flex-col items-center gap-2">
        <Node ref={githubRef} className="h-16 w-16 border-[var(--line-strong)] text-[#111111]">
          <GitBranch className="h-7 w-7" strokeWidth={1.75} />
        </Node>
        <span className="text-xs font-semibold text-[var(--text-dim)]">GitHub</span>
      </div>

      <div className="flex flex-col items-center gap-2">
        <Node ref={centerRef} className="h-20 w-20 !border-[#014251] !bg-[#014251] text-white shadow-[0_14px_34px_rgba(1,66,81,0.28)]">
          <svg viewBox="0 0 20 20" fill="currentColor" className="h-9 w-9">
            <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM9.555 7.168A1 1 0 008 8v4a1 1 0 001.555.832l3-2a1 1 0 000-1.664l-3-2z" clipRule="evenodd" />
          </svg>
        </Node>
        <span className="text-xs font-semibold text-[#111111]">VeriSprint</span>
      </div>

      <div className="flex flex-col items-stretch justify-between gap-4">
        <div className="flex items-center gap-2">
          <Node ref={slackRef} className="h-12 w-12 border-[var(--line-strong)] text-[#014251]">
            <MessageCircle className="h-5 w-5" strokeWidth={1.75} />
          </Node>
          <span className="text-xs font-semibold text-[var(--text-dim)]">Slack digests</span>
        </div>
        <div className="flex items-center gap-2">
          <Node ref={ticketRef} className="h-12 w-12 border-[var(--line-strong)] text-[#014251]">
            <Ticket className="h-5 w-5" strokeWidth={1.75} />
          </Node>
          <span className="text-xs font-semibold text-[var(--text-dim)]">Jira / Linear</span>
        </div>
        <div className="flex items-center gap-2">
          <Node ref={alertRef} className="h-12 w-12 border-[var(--line-strong)] text-[#014251]">
            <Siren className="h-5 w-5" strokeWidth={1.75} />
          </Node>
          <span className="text-xs font-semibold text-[var(--text-dim)]">Drift &amp; risk alerts</span>
        </div>
        <div className="flex items-center gap-2">
          <Node ref={billingRef} className="h-12 w-12 border-[var(--line-strong)] text-[#014251]">
            <CreditCard className="h-5 w-5" strokeWidth={1.75} />
          </Node>
          <span className="text-xs font-semibold text-[var(--text-dim)]">Stripe billing</span>
        </div>
      </div>

      <AnimatedBeam containerRef={containerRef} fromRef={githubRef} toRef={centerRef} pathColor="#d7dbe6" gradientStartColor="#014251" gradientStopColor="#0d9488" duration={4} />
      <AnimatedBeam containerRef={containerRef} fromRef={centerRef} toRef={slackRef} pathColor="#d7dbe6" gradientStartColor="#014251" gradientStopColor="#0d9488" curvature={-40} duration={4.5} delay={0.4} />
      <AnimatedBeam containerRef={containerRef} fromRef={centerRef} toRef={ticketRef} pathColor="#d7dbe6" gradientStartColor="#014251" gradientStopColor="#0d9488" curvature={-10} duration={4.5} delay={0.8} />
      <AnimatedBeam containerRef={containerRef} fromRef={centerRef} toRef={alertRef} pathColor="#d7dbe6" gradientStartColor="#014251" gradientStopColor="#0d9488" curvature={10} duration={4.5} delay={1.2} />
      <AnimatedBeam containerRef={containerRef} fromRef={centerRef} toRef={billingRef} pathColor="#d7dbe6" gradientStartColor="#014251" gradientStopColor="#0d9488" curvature={40} duration={4.5} delay={1.6} />
    </div>
  );
}
