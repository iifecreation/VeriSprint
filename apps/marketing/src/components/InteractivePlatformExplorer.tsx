"use client";

import { useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import gsap from "gsap";
import { Flip } from "gsap/Flip";
import { PRODUCTS } from "@/lib/products";
import { cardAccent } from "@/lib/palette";
import { KineticArrow } from "@/components/ui";
import { ExampleBadge } from "@/components/ui";

const ALL_CAPABILITIES = PRODUCTS.flatMap((product, productIdx) =>
  product.features.map((feature, featIdx) => ({
    id: `${product.slug}::${feature.title}`,
    productSlug: product.slug,
    productName: product.name,
    accentIndex: productIdx + featIdx,
    ...feature,
  }))
);

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Interactive capability matrix powered by GSAP's Flip plugin — filters
 * every listed VeriSprint capability across the product suites with smooth
 * GPU-accelerated layout reflow transitions.
 */
export function InteractivePlatformExplorer({
  defaultFilter = "all",
}: {
  defaultFilter?: string;
}) {
  const [activeFilter, setActiveFilter] = useState<string>(defaultFilter);
  const gridRef = useRef<HTMLDivElement>(null);
  const flipStateRef = useRef<Flip.FlipState | null>(null);

  const handleFilterChange = (slug: string) => {
    if (slug === activeFilter) return;
    if (!prefersReducedMotion() && gridRef.current) {
      gsap.registerPlugin(Flip);
      const targets = gridRef.current.querySelectorAll("[data-flip-card]");
      if (targets.length > 0) {
        flipStateRef.current = Flip.getState(targets);
      }
    }
    setActiveFilter(slug);
  };

  useLayoutEffect(() => {
    const state = flipStateRef.current;
    if (!state || !gridRef.current || prefersReducedMotion()) {
      flipStateRef.current = null;
      return;
    }

    gsap.registerPlugin(Flip);
    const targets = gridRef.current.querySelectorAll("[data-flip-card]");
    Flip.from(state, {
      targets,
      duration: 0.55,
      scale: true,
      absolute: true,
      stagger: { amount: 0.22, from: "start" },
      ease: "power3.inOut",
      onEnter: (elements) =>
        gsap.fromTo(
          elements,
          { opacity: 0, scale: 0.9 },
          { opacity: 1, scale: 1, duration: 0.4, ease: "power2.out" }
        ),
      onLeave: (elements) =>
        gsap.to(elements, { opacity: 0, scale: 0.9, duration: 0.28, ease: "power2.in" }),
    });

    flipStateRef.current = null;
  }, [activeFilter]);

  const visibleCount =
    activeFilter === "all"
      ? ALL_CAPABILITIES.length
      : ALL_CAPABILITIES.filter((c) => c.productSlug === activeFilter).length;

  return (
    <div className="mx-auto max-w-6xl">
      <div className="mb-3 flex justify-end"><ExampleBadge /></div>
      {/* Filter Pill Bar */}
      <div className="mb-8 flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#e7e9f0] bg-white p-3 shadow-xs">
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter platform capabilities by product">
          <button
            type="button"
            role="tab"
            aria-selected={activeFilter === "all"}
            onClick={() => handleFilterChange("all")}
            className={`cursor-pointer rounded-xl px-3.5 py-2 font-mono text-xs font-semibold transition-all ${
              activeFilter === "all"
                ? "bg-[#014251] text-white shadow-xs"
                : "text-[#52576b] hover:bg-[#f4f5f9] hover:text-[#111111]"
            }`}
          >
            All ({ALL_CAPABILITIES.length})
          </button>
          {PRODUCTS.map((p) => {
            const active = activeFilter === p.slug;
            return (
              <button
                key={p.slug}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => handleFilterChange(p.slug)}
                className={`cursor-pointer rounded-xl px-3.5 py-2 font-mono text-xs font-semibold transition-all ${
                  active
                    ? "bg-[#014251] text-white shadow-xs"
                    : "text-[#52576b] hover:bg-[#f4f5f9] hover:text-[#111111]"
                }`}
              >
                {p.name} ({p.features.length})
              </button>
            );
          })}
        </div>

        <span className="px-2 font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
          Showing {visibleCount} capabilities
        </span>
      </div>

      {/* Flip-Animated Grid */}
      <div ref={gridRef} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {ALL_CAPABILITIES.map((cap) => {
          const accent = cardAccent(cap.accentIndex);
          const isVisible = activeFilter === "all" || cap.productSlug === activeFilter;
          const Icon = cap.icon;

          return (
            <div
              key={cap.id}
              data-flip-card
              className={`studio-card group rounded-2xl p-5 transition-colors hover:border-[#014251]/40 ${
                isVisible ? "flex flex-col justify-between" : "hidden"
              }`}
            >
              <div>
                <div className="mb-3.5 flex items-center justify-between">
                  <div className={`flex h-9 w-9 items-center justify-center rounded-xl ${accent.bg} ${accent.text}`}>
                    <Icon className="h-4.5 w-4.5" strokeWidth={2} />
                  </div>
                  <span className="rounded-full border border-[#e7e9f0] bg-[#fafafc] px-2.5 py-0.5 font-mono text-[10px] font-semibold text-[#52576b]">
                    {cap.productName}
                  </span>
                </div>
                <h3 className="text-base font-semibold text-[#111111]">{cap.title}</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-muted)]">{cap.body}</p>
              </div>

              <div className="mt-4 border-t border-[var(--line)] pt-3">
                <Link
                  href={`/platform/${cap.productSlug}`}
                  className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-[#014251] hover:underline"
                >
                  <span>Inspect module</span>
                  <KineticArrow className="h-3 w-3" />
                </Link>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
