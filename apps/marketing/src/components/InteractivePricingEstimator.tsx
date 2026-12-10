"use client";

import { useLayoutEffect, useRef, useState } from "react";
import gsap from "gsap";
import Link from "next/link";
import { GsapScrambleBadge } from "@/components/GsapMotion";
import { KineticArrow } from "@/components/ui";
import { ShimmerButton } from "@/components/magicui/shimmer-button";
import { INSTALL_URL } from "@/lib/config";

const ESTIMATOR_PLANS = [
  {
    key: "team",
    name: "Team",
    low: 12,
    high: 20,
    highlight: "DORA metrics, sprint burndown, Slack digests across multiple repos.",
  },
  {
    key: "growth",
    name: "Growth",
    low: 25,
    high: 35,
    highlight: "Multi-repo intelligence, Investor updates, PR AutoRoute, R&D cost cap reports.",
  },
] as const;

export function InteractivePricingEstimator({
  teamPriceOverride,
  growthPriceOverride,
}: {
  teamPriceOverride?: number;
  growthPriceOverride?: number;
}) {
  const [seats, setSeats] = useState<number>(8);
  const [planKey, setPlanKey] = useState<"team" | "growth">("growth");
  const rangeRef = useRef<HTMLParagraphElement>(null);

  const selectedPlan = ESTIMATOR_PLANS.find((p) => p.key === planKey) ?? ESTIMATOR_PLANS[1];
  const override = planKey === "team" ? teamPriceOverride : growthPriceOverride;

  const lowTotal = (override ?? selectedPlan.low) * seats;
  const highTotal = (override ?? selectedPlan.high) * seats;
  const displayRange = override
    ? `$${lowTotal.toLocaleString()}`
    : `$${lowTotal.toLocaleString()} – $${highTotal.toLocaleString()}`;

  useLayoutEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (!rangeRef.current) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        rangeRef.current,
        { y: 6, opacity: 0.55 },
        { y: 0, opacity: 1, duration: 0.35, ease: "power2.out" }
      );
    });
    return () => ctx.revert();
  }, [displayRange]);

  return (
    <div className="mx-auto max-w-4xl studio-card rounded-3xl p-6 sm:p-8 shadow-sm">
      <div className="flex flex-col gap-4 border-b border-[var(--line)] pb-6 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <GsapScrambleBadge
            text="Seat & Client Portal Estimator"
            className="font-mono text-[11px] font-bold uppercase tracking-wider text-[#0f766e]"
          />
          <h3 className="mt-1 text-xl font-bold text-[#111111]">Estimate your active developer seats</h3>
          <p className="mt-1 text-xs text-[var(--text-muted)]">
            Client Proof-of-Work Portal recipients never count as paid seats.
          </p>
        </div>

        <div className="inline-flex rounded-xl border border-[#e2e5ef] bg-[#f4f5f9] p-1" role="tablist" aria-label="Estimate plan tier">
          {ESTIMATOR_PLANS.map((plan) => {
            const active = plan.key === planKey;
            return (
              <button
                key={plan.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setPlanKey(plan.key)}
                className={`cursor-pointer rounded-lg px-4 py-1.5 font-mono text-xs font-semibold transition-all ${
                  active ? "bg-[#014251] text-white shadow-xs" : "text-[#52576b] hover:text-[#111111]"
                }`}
              >
                {plan.name}
              </button>
            );
          })}
        </div>
      </div>

      <div className="mt-6 grid gap-6 md:grid-cols-12 md:items-center">
        <div className="space-y-4 md:col-span-7">
          <div className="flex items-center justify-between">
            <label htmlFor="seat-slider" className="text-sm font-semibold text-[#111111]">
              Active developer &amp; manager seats
            </label>
            <span className="rounded-full bg-[#eef5f6] px-3 py-1 font-mono text-xs font-bold text-[#014251]">
              {seats} {seats === 1 ? "seat" : "seats"} · Client Portal: $0
            </span>
          </div>

          <input
            id="seat-slider"
            type="range"
            min={1}
            max={60}
            value={seats}
            onChange={(e) => setSeats(Number(e.target.value))}
            className="w-full accent-[#014251] cursor-pointer"
          />

          <div className="flex justify-between font-mono text-[10px] text-[var(--text-dim)]">
            <span>1 dev</span>
            <span>15 devs</span>
            <span>30 devs</span>
            <span>60 devs</span>
          </div>

          <p className="text-xs leading-relaxed text-[var(--text-muted)]">{selectedPlan.highlight}</p>
        </div>

        <div className="rounded-2xl border border-[#e7e9f0] bg-[#fafafc] p-5 md:col-span-5">
          <span className="block font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
            {override ? `Live ${selectedPlan.name} Monthly Total` : `Stated ${selectedPlan.name} Direction`}
          </span>
          <p ref={rangeRef} className="mt-1.5 font-mono text-2xl sm:text-3xl font-bold text-[#111111]">
            {displayRange}
            <span className="text-xs font-normal text-[var(--text-dim)]"> / mo</span>
          </p>
          <p className="mt-2 text-[11px] text-[var(--text-muted)]">
            Includes a 30-day free trial on 1 connected repo with zero credit card required.
          </p>
          <Link href={INSTALL_URL} className="mt-4 block group">
            <ShimmerButton className="w-full py-2.5 text-xs">
              <span>Start 30-day free trial</span>
              <KineticArrow className="h-3.5 w-3.5" />
            </ShimmerButton>
          </Link>
        </div>
      </div>
    </div>
  );
}
