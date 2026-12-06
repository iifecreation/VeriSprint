"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion, useReducedMotion } from "framer-motion";
import { PRODUCTS } from "@/lib/products";
import {
  ShieldCheck,
  BarChart3,
  Radar,
  MessagesSquare,
  HeartHandshake,
  KeyRound,
  LayoutGrid,
  ChevronRight,
  ChevronLeft,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/platform", label: "Platform Hub", icon: LayoutGrid, short: "Overview" },
  { href: "/platform/verification-engine", label: "Verification Engine", icon: ShieldCheck, short: "Verification" },
  { href: "/platform/team-intelligence", label: "Team Intelligence", icon: BarChart3, short: "Intelligence" },
  { href: "/platform/risk-automation", label: "Risk & Automation", icon: Radar, short: "Risk" },
  { href: "/platform/reporting", label: "Communication & Reporting", icon: MessagesSquare, short: "Reporting" },
  { href: "/platform/team-health", label: "Team Health", icon: HeartHandshake, short: "Health" },
  { href: "/platform/enterprise", label: "Enterprise & Compliance", icon: KeyRound, short: "Enterprise" },
];

export function PlatformSubNav() {
  const pathname = usePathname();
  const prefersReduced = useReducedMotion();

  return (
    <div className="border-b border-[var(--line)] bg-[#081013]/85 backdrop-blur-xl sticky top-[62px] z-40 transition-all">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="flex items-center justify-start sm:justify-center gap-1.5 overflow-x-auto py-2.5 no-scrollbar">
          {NAV_ITEMS.map((item) => {
            const isActive = pathname === item.href;
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={isActive ? "page" : undefined}
                className={`relative flex shrink-0 items-center gap-2 rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                  isActive
                    ? "text-[#04201f] font-bold"
                    : "text-[var(--text-muted)] hover:bg-white/[0.06] hover:text-[var(--foreground)]"
                }`}
              >
                {isActive && (
                  <motion.span
                    layoutId={prefersReduced ? undefined : "platform-subnav-active"}
                    transition={{ type: "spring", stiffness: 380, damping: 32 }}
                    className="absolute inset-0 -z-10 rounded-full bg-brand shadow-[0_0_20px_rgba(79,184,196,0.35)]"
                  />
                )}
                <Icon className={`h-3.5 w-3.5 ${isActive ? "text-[#04201f]" : "text-[var(--accent-text-safe)]"}`} strokeWidth={2.2} />
                <span className="hidden md:inline">{item.label}</span>
                <span className="inline md:hidden">{item.short}</span>
              </Link>
            );
          })}
        </div>
      </div>
    </div>
  );
}

export function PlatformPagination({ currentSlug }: { currentSlug: string }) {
  const index = PRODUCTS.findIndex((p) => p.slug === currentSlug);
  if (index === -1) return null;

  const prev = PRODUCTS[(index - 1 + PRODUCTS.length) % PRODUCTS.length];
  const next = PRODUCTS[(index + 1) % PRODUCTS.length];

  return (
    <div className="border-t border-[var(--line)] bg-[var(--background)] py-12">
      <div className="mx-auto max-w-5xl px-6 flex flex-col sm:flex-row items-center justify-between gap-6">
        <Link
          href={`/platform/${prev.slug}`}
          className="group obsidian-panel flex items-center gap-3 rounded-2xl px-5 py-4 w-full sm:w-auto hover:-translate-y-0.5 hover:border-[var(--accent-neon)]/40 transition-all"
        >
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/[0.05] text-[var(--text-dim)] group-hover:text-[var(--accent-text-safe)] transition-colors">
            <ChevronLeft className="h-5 w-5 transition-transform duration-200 group-hover:-translate-x-0.5" />
          </div>
          <div className="text-left">
            <span className="block text-[11px] font-mono uppercase tracking-wider text-[var(--text-dim)]">Previous Product</span>
            <span className="font-semibold text-sm text-[var(--foreground)] group-hover:text-[var(--accent-text-safe)] transition-colors">{prev.name}</span>
          </div>
        </Link>

        <Link
          href="/platform"
          className="text-xs font-mono uppercase tracking-wider font-semibold text-[var(--text-dim)] hover:text-[var(--accent-text-safe)] transition-colors px-4 py-2 rounded-lg hover:bg-white/[0.04]"
        >
          View Platform Architecture →
        </Link>

        <Link
          href={`/platform/${next.slug}`}
          className="group obsidian-panel flex items-center justify-end gap-3 rounded-2xl px-5 py-4 w-full sm:w-auto hover:-translate-y-0.5 hover:border-[var(--accent-neon)]/40 transition-all text-right"
        >
          <div>
            <span className="block text-[11px] font-mono uppercase tracking-wider text-[var(--text-dim)]">Next Product</span>
            <span className="font-semibold text-sm text-[var(--foreground)] group-hover:text-[var(--accent-text-safe)] transition-colors">{next.name}</span>
          </div>
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/[0.05] text-[var(--text-dim)] group-hover:text-[var(--accent-text-safe)] transition-colors">
            <ChevronRight className="h-5 w-5 transition-transform duration-200 group-hover:translate-x-0.5" />
          </div>
        </Link>
      </div>
    </div>
  );
}
