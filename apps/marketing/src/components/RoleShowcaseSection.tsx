"use client";

import { useLayoutEffect, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import gsap from "gsap";
import {
  Building2,
  ClipboardCheck,
  Code2,
  GraduationCap,
  Landmark,
  UserCog,
} from "lucide-react";
import { KineticArrow } from "@/components/ui";
import { GsapScrambleBadge } from "@/components/GsapMotion";
import { cardAccent } from "@/lib/palette";

type RoleItem = {
  id: string;
  icon: typeof Landmark;
  role: string;
  tagline: string;
  need: string;
  feature: string;
  href: string;
  ctaLabel: string;
  image: string;
  imageAlt: string;
  preview: {
    eyebrow: string;
    heading: string;
    bullets: { label: string; value: string; tone: "teal" | "emerald" | "amber" }[];
  };
};

const ROLES: RoleItem[] = [
  {
    id: "founders",
    icon: Landmark,
    role: "Founders & Execs",
    tagline: "Monthly proof before the investor deck",
    need: "Know if progress is real before the next investor update, without pulling an engineer off real work to translate it for you.",
    feature: "Investor Update Generator",
    href: "/platform/reporting",
    ctaLabel: "Explore Reporting & Digests",
    image: "/images/reporting-portal-visual.svg",
    imageAlt: "Stacked verified report folio sheets held by a mineral-teal clasp",
    preview: {
      eyebrow: "Investor Update Draft",
      heading: "August Delivery Rollup · 14 Merged Initiatives",
      bullets: [
        { label: "Billing v2 Idempotency", value: "96/100 Confidence", tone: "emerald" },
        { label: "OIDC + SCIM Enterprise", value: "Verified Shipped", tone: "teal" },
        { label: "R&D Cap Breakdown", value: "ASC 350-40 Ready", tone: "teal" },
      ],
    },
  },
  {
    id: "pms",
    icon: ClipboardCheck,
    role: "Product Managers",
    tagline: "Verify standups without reading diffs",
    need: "Verify standup claims without learning to read a diff yourself — the evidence is already summarized in plain English.",
    feature: "Claimed vs Shipped & Risk Radar",
    href: "/features/claimed-vs-shipped",
    ctaLabel: "Inspect Claimed vs. Shipped",
    image: "/images/claimed-vs-shipped-visual.jpg",
    imageAlt: "Precision brushed-steel calipers aligning anodized prism blocks",
    preview: {
      eyebrow: "Sprint Reconciliation",
      heading: "ENG-123 Moved to Done · Follow-up Raised",
      bullets: [
        { label: "Ticket Claimed", value: "Marked Done in Linear", tone: "amber" },
        { label: "Refund Retry Tests", value: "Not in linked diff", tone: "amber" },
        { label: "Same Question Shown", value: "Dev + PM parity", tone: "teal" },
      ],
    },
  },
  {
    id: "agencies",
    icon: Building2,
    role: "Agency Owners",
    tagline: "Prove billed work with zero repo access",
    need: "Prove billed hours match real delivered work, with a link a client can check any time — no codebase access required.",
    feature: "Client Proof-of-Work Portal",
    href: "/platform/reporting",
    ctaLabel: "See Client Proof Portal",
    image: "/images/platform-ecosystem.jpg",
    imageAlt: "Precision modular anodized aluminum and glass delivery architecture",
    preview: {
      eyebrow: "Tokenized Portal · Acme Co",
      heading: "Branded Read-Only Receipt · Revocable Anytime",
      bullets: [
        { label: "Delivered Milestones", value: "3 features, 2 fixes", tone: "emerald" },
        { label: "Client Seat Billing", value: "$0 / Always Free", tone: "teal" },
        { label: "Source Code Access", value: "Zero Exposure", tone: "teal" },
      ],
    },
  },
  {
    id: "ems",
    icon: UserCog,
    role: "Engineering Managers",
    tagline: "Spot blockers before deadlines slip",
    need: "Spot stuck work and team health signals before they become a missed deadline, not after.",
    feature: "Blocker Nudge Bot & DORA Panel",
    href: "/platform/team-intelligence",
    ctaLabel: "Explore Team Intelligence",
    image: "/images/team-intelligence-visual.jpg",
    imageAlt: "Rising frosted glass telemetry columns and brushed silver spline curve",
    preview: {
      eyebrow: "Delivery & Health Radar",
      heading: "Core Platform Squad · Live 30-Day Telemetry",
      bullets: [
        { label: "PR Review Pickup", value: "1.8h (Elite Band)", tone: "emerald" },
        { label: "Stalled PR Alert", value: "#412 awaiting review 48h", tone: "amber" },
        { label: "Pulse Anonymity", value: "k-Anonymity (n ≥ 5)", tone: "teal" },
      ],
    },
  },
  {
    id: "devs",
    icon: Code2,
    role: "Developers",
    tagline: "Auto-drafted standups, zero busywork",
    need: "Stop re-explaining work in every standup; get credit for real progress automatically, and see the exact same evidence a PM sees about you.",
    feature: "Auto-Drafted Standups",
    href: "/platform/verification-engine",
    ctaLabel: "Inspect Verification Engine",
    image: "/images/hero-evidence-sculpture.jpg",
    imageAlt: "Frosted glass prisms framing the mineral-teal Verification Engine core",
    preview: {
      eyebrow: "Pre-Drafted Morning Update",
      heading: "Ready to Review & Post in 10 Seconds",
      bullets: [
        { label: "PR #312 Merged", value: "Stripe idempotency +4 tests", tone: "emerald" },
        { label: "Orphan Commit Linked", value: "+18 uncredited commits", tone: "teal" },
        { label: "Two-Way Visibility", value: "Identical to PM ledger", tone: "teal" },
      ],
    },
  },
  {
    id: "newhires",
    icon: GraduationCap,
    role: "New Hires",
    tagline: "Onboard from what changed recently",
    need: "Understand an unfamiliar codebase fast, from docs generated off what actually changed recently and why.",
    feature: "Onboarding Doc Generator",
    href: "/docs",
    ctaLabel: "Read Role Onboarding Guide",
    image: "/images/pipeline-architecture.jpg",
    imageAlt: "Sequential architectural pipeline tiles along a precision rail",
    preview: {
      eyebrow: "Living Codebase Guide",
      heading: "AI Repo Chat & Architecture Digest",
      bullets: [
        { label: "Cited Answer Search", value: "pgvector + FTS", tone: "teal" },
        { label: "Recent Refactors", value: "Auto-summarized by PR", tone: "emerald" },
        { label: "Suggested Reviewers", value: "Real git file history", tone: "teal" },
      ],
    },
  },
];

const TONE_CLASS = {
  teal: "border-[#cde0e4] bg-[#eef5f6] text-[#014251]",
  emerald: "border-emerald-200 bg-emerald-50 text-emerald-800",
  amber: "border-amber-200 bg-amber-50 text-amber-800",
} as const;

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function RoleShowcaseSection() {
  const [activeId, setActiveId] = useState<string>(ROLES[0].id);
  const panelRef = useRef<HTMLDivElement>(null);

  const activeIndex = ROLES.findIndex((r) => r.id === activeId);
  const current = ROLES[activeIndex >= 0 ? activeIndex : 0];
  const currentAccent = cardAccent(activeIndex >= 0 ? activeIndex : 0);

  useLayoutEffect(() => {
    if (prefersReducedMotion() || !panelRef.current) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        panelRef.current,
        { opacity: 0.4, y: 12, scale: 0.99 },
        {
          opacity: 1,
          y: 0,
          scale: 1,
          duration: 0.45,
          ease: "power3.out",
          clearProps: "transform",
        }
      );
    });

    return () => ctx.revert();
  }, [activeId]);

  return (
    <div className="mx-auto max-w-6xl">
      <div className="grid gap-6 lg:grid-cols-12 lg:items-stretch">
        {/* Left Role Switcher Index */}
        <div
          role="tablist"
          aria-label="Select a team role"
          className="grid gap-2.5 sm:grid-cols-2 lg:col-span-5 lg:grid-cols-1"
        >
          {ROLES.map((item, i) => {
            const selected = item.id === current.id;
            const accent = cardAccent(i);
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActiveId(item.id)}
                className={`group flex cursor-pointer items-center gap-3.5 rounded-2xl border p-3.5 text-left transition-all ${
                  selected
                    ? "border-[#014251] bg-white shadow-[0_8px_24px_-8px_rgba(1,66,81,0.18)] ring-1 ring-[#014251]/15"
                    : "border-[#e7e9f0] bg-white/75 hover:border-[#cfd4e2] hover:bg-white"
                }`}
              >
                <div
                  className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl transition-colors ${
                    selected ? "bg-[#014251] text-white" : `${accent.bg} ${accent.text}`
                  }`}
                >
                  <Icon className="h-5 w-5" strokeWidth={2} />
                </div>

                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className={`text-sm font-bold ${selected ? "text-[#111111]" : "text-[#2c3140]"}`}>
                      {item.role}
                    </span>
                    <span
                      className={`hidden font-mono text-[10px] font-semibold uppercase tracking-wider sm:inline ${
                        selected ? "text-[#0f766e]" : "text-[var(--text-dim)]"
                      }`}
                    >
                      0{i + 1}
                    </span>
                  </div>
                  <p className="mt-0.5 truncate text-xs text-[var(--text-muted)]">{item.tagline}</p>
                </div>
              </button>
            );
          })}
        </div>

        {/* Right Interactive Role Stage */}
        <div className="lg:col-span-7">
          <div
            ref={panelRef}
            role="tabpanel"
            aria-label={current.role}
            className="studio-card flex h-full flex-col overflow-hidden rounded-3xl bg-white"
          >
            {/* Top Artwork Header */}
            <div className="relative h-52 overflow-hidden border-b border-[var(--line)] bg-[#fafafc] sm:h-60">
              <Image
                src={current.image}
                alt={current.imageAlt}
                width={800}
                height={560}
                unoptimized
                className="h-full w-full object-cover"
              />
              <div className="absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-black/30 to-transparent pointer-events-none" />
              <div className="absolute bottom-3.5 left-4 right-4 flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-[#e7e9f0] bg-white/95 px-3 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-[#014251] shadow-xs backdrop-blur-xs">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#0d9488]" aria-hidden />
                  <GsapScrambleBadge text={current.feature} />
                </span>
                <span className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider bg-white/95 ${currentAccent.text} border-[#e7e9f0]`}>
                  {current.role}
                </span>
              </div>
            </div>

            {/* Body & Role Workflow Preview */}
            <div className="flex flex-1 flex-col justify-between p-6 sm:p-8">
              <div>
                <h3 className="text-2xl font-semibold tracking-tight text-[#111111]">{current.role}</h3>
                <p className="mt-2.5 text-sm sm:text-base leading-relaxed text-[var(--text-muted)]">{current.need}</p>

                {/* Role-specific Monday Artifact Preview */}
                <div className="mt-6 rounded-2xl border border-[#e7e9f0] bg-[#fafafc] p-4 sm:p-5">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[#e7e9f0] pb-2.5">
                    <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-[#0f766e]">
                      {current.preview.eyebrow}
                    </span>
                    <span className="font-mono text-[11px] font-semibold text-[#111111]">
                      {current.preview.heading}
                    </span>
                  </div>

                  <div className="grid gap-2.5 sm:grid-cols-3">
                    {current.preview.bullets.map((b) => (
                      <div key={b.label} className="rounded-xl border border-[#e7e9f0] bg-white p-3">
                        <p className="text-[11px] font-semibold text-[#52576b]">{b.label}</p>
                        <span
                          className={`mt-1.5 inline-block rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold ${TONE_CLASS[b.tone]}`}
                        >
                          {b.value}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              <div className="mt-6 flex items-center justify-between border-t border-[var(--line)] pt-5">
                <div className="text-xs font-mono text-[var(--text-dim)]">
                  Key capability: <strong className="text-[#111111]">{current.feature}</strong>
                </div>
                <Link
                  href={current.href}
                  className="group inline-flex items-center gap-1.5 text-sm font-bold text-[#014251] hover:underline"
                >
                  <span>{current.ctaLabel}</span>
                  <KineticArrow className="h-4 w-4" />
                </Link>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
