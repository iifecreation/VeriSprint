"use client";

import { useRef } from "react";
import Link from "next/link";
import { motion, useReducedMotion, useScroll, useTransform } from "framer-motion";
import { Check, MessagesSquare, Radar, ShieldCheck, TrendingUp } from "lucide-react";
import { AnimatedProgressBar } from "@/components/AnimatedProgressBar";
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

function StickyFeatureCard({ item, index, total }: { item: ShowcaseFeatureItem; index: number; total: number }) {
  const cardRef = useRef<HTMLDivElement>(null);
  const prefersReduced = useReducedMotion();
  const { scrollYProgress } = useScroll({
    target: cardRef,
    offset: ["start start", "end start"],
  });

  // Matches Kerny's `.feature-card-recede` depth — top card stays flat; earlier cards recede slightly as later cards pass over
  const scale = useTransform(scrollYProgress, [0, 1], [1, index === total - 1 ? 1 : 0.94]);
  const opacity = useTransform(scrollYProgress, [0, 1], [1, index === total - 1 ? 1 : 0.78]);
  const Icon = ICONS[item.iconKey];

  return (
    <div ref={cardRef} style={{ top: `${88 + index * 16}px` }} className="lg:sticky">
      <motion.div
        style={prefersReduced ? undefined : { scale, opacity }}
        className="rounded-[32px] border border-white/10 bg-[#22252e] p-8 sm:p-11 shadow-[0_28px_70px_-16px_rgba(0,0,0,0.65)] origin-top"
      >
        <div className="grid gap-8 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-6">
            <p className="font-mono text-xs font-semibold uppercase tracking-widest text-[#5ed0dc] mb-3">
              {item.eyebrow}
            </p>
            <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-white/10 text-[#5ed0dc]">
              <Icon className="h-5 w-5" strokeWidth={2} />
            </div>
            <h3 className="text-2xl sm:text-3xl font-semibold tracking-tight text-white mb-3">{item.title}</h3>
            <p className="text-[#b3b9ca] leading-relaxed">{item.body}</p>
            {item.href && (
              <Link href={item.href} className="group mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-[#5ed0dc] hover:underline">
                <span>Learn more</span>
                <KineticArrow className="h-3.5 w-3.5" />
              </Link>
            )}
          </div>

          <div className="lg:col-span-6">
            <div className="rounded-2xl border border-white/10 bg-[#15171c] p-6 font-mono text-xs">
              <div className="flex items-center justify-between">
                <span className="text-[#8e95aa] uppercase tracking-wider">{item.mock.label}</span>
                <span className="rounded-full bg-[#0d9488]/20 px-3 py-1 font-bold text-[#5ed0dc]">
                  {item.mock.value}
                </span>
              </div>
              <AnimatedProgressBar progress={item.mock.progress} />
              <div className="mt-4 flex items-start gap-2.5 text-[#c7cddc]">
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-[#5ed0dc]" />
                <span>{item.mock.note}</span>
              </div>
            </div>
          </div>
        </div>
      </motion.div>
    </div>
  );
}

export function StickyShowcaseStack({ items }: { items: ShowcaseFeatureItem[] }) {
  return (
    <div className="mx-auto max-w-5xl space-y-8">
      {items.map((item, i) => (
        <StickyFeatureCard key={item.title} item={item} index={i} total={items.length} />
      ))}
    </div>
  );
}
