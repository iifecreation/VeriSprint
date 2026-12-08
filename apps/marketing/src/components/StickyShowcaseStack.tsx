"use client";

import { useRef } from "react";
import Link from "next/link";
import { motion, useReducedMotion, useScroll, useTransform, type MotionValue } from "framer-motion";
import { Check, FileCode2, GitCommit, MessagesSquare, Radar, ShieldCheck, Sparkles, TrendingUp } from "lucide-react";
import { KineticArrow } from "@/components/ui";

export type ShowcaseFeatureItem = {
  iconKey: "shield" | "radar" | "chat" | "trend";
  title: string;
  eyebrow: string;
  body: string;
  mock: { label: string; value: string; note: string; progress: number };
  href?: string;
};

const ICONS = {
  shield: ShieldCheck,
  radar: Radar,
  chat: MessagesSquare,
  trend: TrendingUp,
} as const;

function CardVisual({ item }: { item: ShowcaseFeatureItem }) {
  const prefersReduced = useReducedMotion();

  if (item.iconKey === "shield") {
    return (
      <div className="rounded-2xl border border-white/10 bg-[#14161c] p-6 font-mono text-xs space-y-4">
        <div className="flex items-center justify-between border-b border-white/10 pb-4">
          <div className="flex items-center gap-2 text-[#7ce0eb]">
            <GitCommit className="h-4 w-4" />
            <span>{item.mock.label}</span>
          </div>
          <span className="rounded-full border border-emerald-400/30 bg-emerald-400/10 px-3 py-1 font-bold text-emerald-300">
            {item.mock.value}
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
              <span>Diff shipped cleanly</span>
              <span className="text-[#5ed0dc]">+50</span>
            </div>
            <div className="flex justify-between rounded-lg bg-white/[0.04] px-3 py-1.5">
              <span>Regression tests added</span>
              <span className="text-[#5ed0dc]">+25</span>
            </div>
            <div className="flex justify-between rounded-lg bg-white/[0.04] px-3 py-1.5">
              <span>Call-graph entrypoints</span>
              <span className="text-[#5ed0dc]">+15</span>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (item.iconKey === "radar") {
    return (
      <div className="rounded-2xl border border-white/10 bg-[#14161c] p-6 font-mono text-xs space-y-4">
        <div className="flex items-center justify-between">
          <span className="text-[#9aa1b4]">{item.mock.label} • Claimed Done in Linear</span>
          <span className="rounded-full border border-amber-400/30 bg-amber-400/10 px-2.5 py-0.5 font-semibold text-amber-300">
            {item.mock.value}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-3 text-[11px]">
          <div className="rounded-xl border border-white/10 bg-white/[0.03] p-3">
            <span className="block text-[10px] uppercase text-[#8a91a4]">Ticket Claim</span>
            <p className="mt-1 text-white font-semibold">Status → Done</p>
          </div>
          <div className="rounded-xl border border-amber-400/25 bg-amber-400/5 p-3">
            <span className="block text-[10px] uppercase text-amber-300">Git Ledger</span>
            <p className="mt-1 text-amber-200 font-semibold">0 test files touched</p>
          </div>
        </div>

        <div className="rounded-xl border border-white/10 bg-white/[0.03] p-3.5 text-[#d7dce8] leading-relaxed">
          <span className="block text-[10px] uppercase text-[#5ed0dc] mb-1">Constructive standup question</span>
          &ldquo;{item.mock.note}&rdquo;
        </div>
      </div>
    );
  }

  if (item.iconKey === "chat") {
    return (
      <div className="rounded-2xl border border-white/10 bg-[#14161c] p-6 font-mono text-xs space-y-3.5">
        <div className="rounded-xl border border-white/10 bg-white/[0.04] px-3.5 py-2.5 text-[#e6e9f2]">
          <span className="text-[#5ed0dc] font-bold">you &gt; </span>
          Did we ship the checkout redesign this week?
        </div>

        <div className="rounded-xl border border-[#5ed0dc]/25 bg-[#014251]/35 p-4 space-y-2.5">
          <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-[#7ce0eb]">
            <Sparkles className="h-3 w-3" />
            <span>pgvector + FTS verified answer</span>
          </div>
          <p className="text-[#eef2f6] leading-relaxed">{item.mock.note}</p>
          <div className="flex flex-wrap gap-2 pt-1 text-[10px] text-[#9ecdd4]">
            <span className="inline-flex items-center gap-1 rounded-md border border-white/10 bg-black/30 px-2 py-1">
              <FileCode2 className="h-3 w-3" />
              routers/checkout.py
            </span>
            <span className="inline-flex items-center gap-1 rounded-md border border-white/10 bg-black/30 px-2 py-1">
              <FileCode2 className="h-3 w-3" />
              tests/test_checkout.py
            </span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-white/10 bg-[#14161c] p-6 font-mono text-xs space-y-4">
      <div className="flex items-center justify-between">
        <span className="text-[#9aa1b4]">{item.mock.label} — Real Velocity</span>
        <span className="rounded-full bg-[#0d9488]/20 px-3 py-1 font-bold text-[#7ce0eb]">{item.mock.value}</span>
      </div>

      <svg viewBox="0 0 320 96" className="h-24 w-full overflow-visible" aria-hidden>
        <line x1="8" y1="84" x2="312" y2="84" stroke="rgba(255,255,255,0.1)" strokeWidth="1" />
        <path
          d="M 12 16 L 110 38 L 210 56 L 308 78"
          fill="none"
          stroke="rgba(255,255,255,0.22)"
          strokeWidth="2"
          strokeDasharray="4 4"
        />
        <motion.path
          d="M 12 16 C 72 22, 128 32, 175 46 C 228 62, 268 72, 308 78"
          fill="none"
          stroke="#5ed0dc"
          strokeWidth="3"
          strokeLinecap="round"
          initial={{ pathLength: prefersReduced ? 1 : 0 }}
          whileInView={{ pathLength: 1 }}
          viewport={{ once: true, margin: "-40px" }}
          transition={{ duration: 1.1, ease: [0.16, 1, 0.3, 1] }}
        />
        <circle cx="175" cy="46" r="4" fill="#5ed0dc" />
        <circle cx="308" cy="78" r="4" fill="#34d399" />
      </svg>

      <div className="flex items-center justify-between text-[11px] text-[#9aa1b4]">
        <span className="flex items-center gap-1.5">
          <Check className="h-3.5 w-3.5 text-[#5ed0dc]" />
          <span>{item.mock.note}</span>
        </span>
        <span className="text-white/50">Day 1 → 14</span>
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
  const targetScale = 1 - (total - 1 - index) * 0.045;
  const scale = useTransform(progress, [stepStart, 1], [1, targetScale]);
  const overlayOpacity = useTransform(progress, [stepStart, 1], [0, index === total - 1 ? 0 : 0.28]);

  return (
    <div
      style={{
        top: `${96 + index * 22}px`,
        zIndex: 10 + index,
      }}
      className="sticky mb-[18vh] sm:mb-[22vh] last:mb-0"
    >
      <motion.article
        style={prefersReduced ? undefined : { scale }}
        className="relative origin-top overflow-hidden rounded-[32px] border border-white/15 bg-[#1f222b] p-7 sm:p-11 shadow-[0_-12px_40px_-10px_rgba(0,0,0,0.6),0_32px_80px_-20px_rgba(0,0,0,0.85)]"
      >
        {/* Top subtle edge sheen */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-10 top-0 h-px bg-gradient-to-r from-transparent via-[#5ed0dc]/40 to-transparent"
        />

        {/* Progressive depth dim as subsequent cards stack over top */}
        {!prefersReduced && (
          <motion.div
            aria-hidden
            style={{ opacity: overlayOpacity }}
            className="pointer-events-none absolute inset-0 z-20 bg-[#0d0f13]"
          />
        )}

        <div className="relative z-10 grid gap-8 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-6">
            <div className="mb-4 flex items-center gap-3">
              <span className="inline-flex h-7 items-center rounded-full border border-white/15 bg-white/[0.06] px-3 font-mono text-[11px] font-semibold text-[#7ce0eb]">
                0{index + 1} / 0{total}
              </span>
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-[#9aa1b4]">
                {item.eyebrow.replace(/^\d+\s*—\s*/, "")}
              </span>
            </div>

            <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-[#014251] text-[#7ce0eb] ring-1 ring-white/10">
              <Icon className="h-5 w-5" strokeWidth={2} />
            </div>

            <h3 className="text-2xl sm:text-3xl font-semibold tracking-tight text-white mb-3">{item.title}</h3>
            <p className="text-[#b3b9ca] leading-relaxed">{item.body}</p>

            {item.href && (
              <Link
                href={item.href}
                className="group mt-5 inline-flex items-center gap-1.5 text-sm font-semibold text-[#7ce0eb] hover:underline"
              >
                <span>Explore workflow</span>
                <KineticArrow className="h-3.5 w-3.5" />
              </Link>
            )}
          </div>

          <div className="lg:col-span-6">
            <CardVisual item={item} />
          </div>
        </div>
      </motion.article>
    </div>
  );
}

/**
 * Scroll-linked sticky card stack (Kerny `.features-cards` deck mechanics) with
 * bespoke live interactive visuals inside every capability card.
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
