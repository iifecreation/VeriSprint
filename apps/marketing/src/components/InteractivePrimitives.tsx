"use client";

import { useId, useState, type ReactNode } from "react";

/**
 * Crisp studio accordion item pairing Oxnod's morphing +/- crossbars with
 * smooth CSS grid-row intrinsic expansion (`0fr` -> `1fr`), keeping FAQ
 * content in the SSR DOM for search/SEO while skipping focus when collapsed.
 */
export function AnimatedFAQItem({ question, answer }: { question: string; answer: ReactNode }) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  return (
    <div className="group border-b border-[var(--line)] last:border-b-0 transition-colors">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((v) => !v)}
        className="flex w-full cursor-pointer items-center justify-between gap-4 py-6 text-left text-base sm:text-lg font-semibold text-[var(--foreground)] transition-colors hover:text-[var(--brand-deep)] focus-visible:outline-none"
      >
        <span>{question}</span>
        <span
          aria-hidden="true"
          className={`relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full border transition-all duration-300 ${
            open
              ? "border-[#014251] bg-[#014251] text-white"
              : "border-[var(--line-strong)] bg-[#fafafc] text-[var(--foreground)] group-hover:border-[#014251]/40"
          }`}
        >
          <span className={`absolute h-[1.5px] w-3 rounded-full transition-colors ${open ? "bg-white" : "bg-[#111111]"}`} />
          <span
            className={`absolute h-3 w-[1.5px] rounded-full transition-all duration-300 ${
              open ? "scale-y-0 rotate-90 bg-white opacity-0" : "scale-y-100 bg-[#111111] opacity-100"
            }`}
          />
        </span>
      </button>

      <div
        id={panelId}
        aria-hidden={!open}
        {...(!open ? { inert: true } : {})}
        className={`grid transition-[grid-template-rows,opacity] duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] motion-reduce:transition-none ${
          open ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0 pointer-events-none"
        }`}
      >
        <div className="min-h-0 overflow-hidden">
          <div className="max-w-3xl pb-6 text-sm sm:text-base leading-relaxed text-[var(--text-muted)]">{answer}</div>
        </div>
      </div>
    </div>
  );
}
