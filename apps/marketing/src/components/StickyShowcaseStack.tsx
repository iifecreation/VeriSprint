"use client";

import { useRef } from "react";
import Link from "next/link";
import { motion, useReducedMotion, useScroll, useTransform, type MotionValue } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Check,
  FileCode2,
  GitCommit,
  HeartHandshake,
  KeyRound,
  Lock,
  MessagesSquare,
  Radar,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { KineticArrow } from "@/components/ui";
import { ExampleBadge } from "@/components/ui";

export type ShowcaseFeatureItem = {
  iconKey: "verification" | "intelligence" | "risk" | "reporting" | "health" | "enterprise";
  title: string;
  eyebrow: string;
  body: string;
  highlights: string[];
  href: string;
};

const ICONS = {
  verification: ShieldCheck,
  intelligence: BarChart3,
  risk: Radar,
  reporting: MessagesSquare,
  health: HeartHandshake,
  enterprise: KeyRound,
} as const;

function CardVisual({ item }: { item: ShowcaseFeatureItem }) {
  const prefersReduced = useReducedMotion();

  if (item.iconKey === "verification") {
    return (
      <div className="rounded-2xl border border-white/10 bg-[#14161c] p-6 font-mono text-xs space-y-4">
        <div className="flex items-center justify-between border-b border-white/10 pb-4">
          <div className="flex items-center gap-2 text-[#7ce0eb]">
            <GitCommit className="h-4 w-4" />
            <span>ENG-409 · PR #1042</span>
          </div>
          <span className="rounded-full border border-emerald-400/30 bg-emerald-400/10 px-3 py-1 font-bold text-emerald-300">
            90 / 100
          </span>
        </div>

        <div className="flex items-center gap-5">
          <div className="relative h-16 w-16 shrink-0">
            <svg viewBox="0 0 36 36" className="h-full w-full -rotate-90" aria-hidden>
              <circle cx="18" cy="18" r="14" fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="3.2" />
              <motion.circle
                cx="18"
                cy="18"
                r="14"
                fill="none"
                stroke="#5ed0dc"
                strokeWidth="3.2"
                strokeLinecap="round"
                strokeDasharray="87.96"
                initial={{ strokeDashoffset: prefersReduced ? 8.8 : 87.96 }}
                whileInView={{ strokeDashoffset: 8.8 }}
                viewport={{ once: true, margin: "-40px" }}
                transition={{ duration: 0.9, ease: [0.16, 1, 0.3, 1] }}
              />
            </svg>
            <span className="absolute inset-0 flex items-center justify-center text-sm font-bold text-white">90</span>
          </div>
          <div className="grid flex-1 gap-1.5 text-[11px] text-[#c7cddc]">
            <div className="flex justify-between rounded-lg bg-white/[0.04] px-3 py-1.5">
              <span>Tests added + call graph</span>
              <span className="text-[#5ed0dc]">+65</span>
            </div>
            <div className="flex justify-between rounded-lg bg-white/[0.04] px-3 py-1.5">
              <span>Provenance: Original vs AI</span>
              <span className="text-[#5ed0dc]">+25</span>
            </div>
            <div className="flex justify-between rounded-lg bg-white/[0.04] px-3 py-1.5">
              <span>Claimed Done vs Shipped</span>
              <span className="text-emerald-300">Aligned</span>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (item.iconKey === "intelligence") {
    return (
      <div className="rounded-2xl border border-white/10 bg-[#14161c] p-6 font-mono text-xs space-y-4">
        <div className="flex items-center justify-between">
          <span className="text-[#9aa1b4]">DORA &amp; Confidence Burndown</span>
          <span className="rounded-full bg-[#0d9488]/20 px-3 py-1 font-bold text-[#7ce0eb]">Elite Band</span>
        </div>

        <svg viewBox="0 0 320 90" className="h-22 w-full overflow-visible" aria-hidden>
          <line x1="8" y1="78" x2="312" y2="78" stroke="rgba(255,255,255,0.1)" strokeWidth="1" />
          <path
            d="M 12 14 L 110 34 L 210 52 L 308 74"
            fill="none"
            stroke="rgba(255,255,255,0.22)"
            strokeWidth="2"
            strokeDasharray="4 4"
          />
          <motion.path
            d="M 12 14 C 72 20, 128 30, 175 44 C 228 60, 268 70, 308 74"
            fill="none"
            stroke="#5ed0dc"
            strokeWidth="3"
            strokeLinecap="round"
            initial={{ pathLength: prefersReduced ? 1 : 0 }}
            whileInView={{ pathLength: 1 }}
            viewport={{ once: true, margin: "-40px" }}
            transition={{ duration: 1.0, ease: [0.16, 1, 0.3, 1] }}
          />
          <circle cx="175" cy="44" r="4" fill="#5ed0dc" />
          <circle cx="308" cy="74" r="4" fill="#34d399" />
        </svg>

        <div className="grid grid-cols-3 gap-2 text-[11px] text-[#c7cddc]">
          <div className="rounded-lg bg-white/[0.04] px-2.5 py-1.5">
            <span className="block text-[10px] text-[#8a91a4]">Lead Time</span>
            <span className="font-bold text-white">4.2 hrs</span>
          </div>
          <div className="rounded-lg bg-white/[0.04] px-2.5 py-1.5">
            <span className="block text-[10px] text-[#8a91a4]">CapEx Split</span>
            <span className="font-bold text-[#5ed0dc]">72.4% R&amp;D</span>
          </div>
          <div className="rounded-lg bg-white/[0.04] px-2.5 py-1.5">
            <span className="block text-[10px] text-[#8a91a4]">Goal Sync</span>
            <span className="font-bold text-emerald-300">On Track</span>
          </div>
        </div>
      </div>
    );
  }

  if (item.iconKey === "risk") {
    return (
      <div className="rounded-2xl border border-white/10 bg-[#14161c] p-6 font-mono text-xs space-y-3">
        <div className="flex items-center justify-between border-b border-white/10 pb-3">
          <span className="text-[#9aa1b4]">Proactive Detectors Active</span>
          <span className="rounded-full border border-amber-400/30 bg-amber-400/10 px-2.5 py-0.5 font-semibold text-amber-300">
            2 Signals Flagged
          </span>
        </div>

        <div className="rounded-xl border border-amber-400/25 bg-amber-400/5 p-3.5 space-y-1">
          <div className="flex items-center gap-2 text-amber-300 font-bold text-[11px]">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            <span>Ticket Drift • ENG-512 (+340 LOC migrations)</span>
          </div>
          <p className="text-[#cfd5e4] text-[11px]">Scope expanded outside payment gateway — question posted in standup.</p>
        </div>

        <div className="flex items-center justify-between rounded-xl border border-white/10 bg-white/[0.03] px-3.5 py-2.5 text-[11px]">
          <span className="text-[#d7dce8]">Orphan Commit e4b9c1f → 1-click link</span>
          <span className="text-[#5ed0dc] font-bold">PR AutoRoute Ready</span>
        </div>
      </div>
    );
  }

  if (item.iconKey === "reporting") {
    return (
      <div className="rounded-2xl border border-white/10 bg-[#14161c] p-6 font-mono text-xs space-y-3">
        <div className="rounded-xl border border-white/10 bg-white/[0.04] px-3.5 py-2.5 text-[#e6e9f2]">
          <span className="text-[#5ed0dc] font-bold">you &gt; </span>
          Did we ship checkout &amp; client milestone reporting?
        </div>

        <div className="rounded-xl border border-[#5ed0dc]/25 bg-[#014251]/35 p-3.5 space-y-2">
          <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-[#7ce0eb]">
            <span className="inline-flex items-center gap-1.5">
              <Sparkles className="h-3 w-3" /> pgvector + MCP Server
            </span>
            <span className="text-emerald-300">Client Portal Live</span>
          </div>
          <p className="text-[#eef2f6] leading-relaxed text-[11px]">
            Yes — PR #412 verified with tests. Standups, Investor Update, and Client Portal all updated from one ledger.
          </p>
          <div className="flex flex-wrap gap-2 text-[10px] text-[#9ecdd4]">
            <span className="inline-flex items-center gap-1 rounded-md border border-white/10 bg-black/30 px-2 py-1">
              <FileCode2 className="h-3 w-3" />
              routers/checkout.py
            </span>
            <span className="inline-flex items-center gap-1 rounded-md border border-white/10 bg-black/30 px-2 py-1">
              <Lock className="h-3 w-3" />
              Claude / Cursor MCP
            </span>
          </div>
        </div>
      </div>
    );
  }

  if (item.iconKey === "health") {
    return (
      <div className="rounded-2xl border border-white/10 bg-[#14161c] p-6 font-mono text-xs space-y-3.5">
        <div className="flex items-center justify-between border-b border-white/10 pb-3">
          <span className="text-[#9aa1b4]">Anonymous Team Health &amp; Agreements</span>
          <span className="rounded-full bg-emerald-400/10 border border-emerald-400/25 px-2.5 py-0.5 font-semibold text-emerald-300">
            100% Anonymous
          </span>
        </div>

        <div className="space-y-2.5 text-[11px]">
          <div>
            <div className="flex justify-between text-[#cfd5e4] mb-1">
              <span>Working Agreement: PR Size &lt; 400 LOC</span>
              <span className="text-[#5ed0dc] font-bold">92% met</span>
            </div>
            <div className="h-2 w-full rounded-full bg-white/10 overflow-hidden">
              <div className="h-full rounded-full bg-[#5ed0dc]" style={{ width: "92%" }} />
            </div>
          </div>

          <div>
            <div className="flex justify-between text-[#cfd5e4] mb-1">
              <span>Review SLA (&lt; 4 hrs) • Pulse Correlation</span>
              <span className="text-emerald-300 font-bold">84% met</span>
            </div>
            <div className="h-2 w-full rounded-full bg-white/10 overflow-hidden">
              <div className="h-full rounded-full bg-emerald-400" style={{ width: "84%" }} />
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-white/10 bg-[#14161c] p-6 font-mono text-xs space-y-3.5">
      <div className="flex items-center justify-between border-b border-white/10 pb-3">
        <span className="inline-flex items-center gap-1.5 text-[#7ce0eb] font-semibold">
          <Activity className="h-3.5 w-3.5" />
          Private VPC + OIDC / SCIM
        </span>
        <span className="rounded-full bg-[#0d9488]/20 px-2.5 py-0.5 font-bold text-[#7ce0eb]">0 Bytes Training</span>
      </div>

      <div className="space-y-2 text-[11px] text-[#cfd5e4]">
        <div className="flex items-center justify-between rounded-lg bg-white/[0.04] px-3 py-2">
          <span>export.cost_capitalization_q3</span>
          <span className="text-[#8a91a4]">OrgAdmin · CSV</span>
        </div>
        <div className="flex items-center justify-between rounded-lg bg-white/[0.04] px-3 py-2">
          <span>llm_gateway: vllm://internal-vpc</span>
          <span className="text-emerald-300">Zero Egress</span>
        </div>
        <div className="flex items-center justify-between rounded-lg bg-white/[0.04] px-3 py-2">
          <span>oidc.sso + scim.provisioning</span>
          <span className="text-[#5ed0dc]">Active</span>
        </div>
      </div>
    </div>
  );
}

function DeckCard({
  item,
  index,
  total,
  progress,
}: {
  item: ShowcaseFeatureItem;
  index: number;
  total: number;
  progress: MotionValue<number>;
}) {
  const prefersReduced = useReducedMotion();
  const Icon = ICONS[item.iconKey];

  const stepStart = index / total;
  const targetScale = 1 - (total - 1 - index) * 0.032;
  const scale = useTransform(progress, [stepStart, 1], [1, targetScale]);
  const overlayOpacity = useTransform(progress, [stepStart, 1], [0, index === total - 1 ? 0 : 0.24]);

  return (
    <div
      style={{
        top: `${84 + index * 18}px`,
        zIndex: 10 + index,
      }}
      className="sticky mb-[14vh] sm:mb-[18vh] last:mb-0"
    >
      <motion.article
        style={prefersReduced ? undefined : { scale }}
        className="relative origin-top overflow-hidden rounded-[32px] border border-white/15 bg-[#1f222b] p-7 sm:p-10 shadow-[0_-12px_40px_-10px_rgba(0,0,0,0.6),0_32px_80px_-20px_rgba(0,0,0,0.85)]"
      >
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-10 top-0 h-px bg-gradient-to-r from-transparent via-[#5ed0dc]/40 to-transparent"
        />

        {!prefersReduced && (
          <motion.div
            aria-hidden
            style={{ opacity: overlayOpacity }}
            className="pointer-events-none absolute inset-0 z-20 bg-[#0d0f13]"
          />
        )}

        <div className="relative z-10 grid gap-8 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-6">
            <div className="mb-3 flex items-center gap-3">
              <span className="inline-flex h-7 items-center rounded-full border border-white/15 bg-white/[0.06] px-3 font-mono text-[11px] font-semibold text-[#7ce0eb]">
                0{index + 1} / 0{total}
              </span>
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-[#9aa1b4]">
                {item.eyebrow}
              </span>
            </div>

            <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-2xl bg-[#014251] text-[#7ce0eb] ring-1 ring-white/10">
              <Icon className="h-5 w-5" strokeWidth={2} />
            </div>

            <h3 className="text-2xl sm:text-3xl font-semibold tracking-tight text-white mb-2.5">{item.title}</h3>
            <p className="text-sm sm:text-base text-[#b3b9ca] leading-relaxed">{item.body}</p>

            <div className="mt-4 flex flex-wrap gap-2">
              {item.highlights.map((tag) => (
                <span
                  key={tag}
                  className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 font-mono text-[11px] text-[#cfd5e4]"
                >
                  <Check className="h-3 w-3 text-[#5ed0dc]" strokeWidth={2.5} />
                  <span>{tag}</span>
                </span>
              ))}
            </div>

            <Link
              href={item.href}
              className="group mt-5 inline-flex items-center gap-1.5 text-sm font-semibold text-[#7ce0eb] hover:underline"
            >
              <span>Explore {item.title}</span>
              <KineticArrow className="h-3.5 w-3.5" />
            </Link>
          </div>

          <div className="lg:col-span-6">
            <div className="mb-2 flex justify-end"><ExampleBadge tone="dark" /></div>
            <CardVisual item={item} />
          </div>
        </div>
      </motion.article>
    </div>
  );
}

/**
 * Scroll-linked sticky card stack covering all 6 VeriSprint product areas
 * so the homepage showcases the full platform depth rather than just 4 tools.
 */
export function StickyShowcaseStack({ items }: { items: ShowcaseFeatureItem[] }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ["start start", "end end"],
  });

  return (
    <div ref={containerRef} className="relative mx-auto max-w-5xl pb-8">
      {items.map((item, i) => (
        <DeckCard key={item.title} item={item} index={i} total={items.length} progress={scrollYProgress} />
      ))}
    </div>
  );
}
