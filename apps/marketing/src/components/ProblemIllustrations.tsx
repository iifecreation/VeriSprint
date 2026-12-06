"use client";

import { motion, useInView, useReducedMotion } from "framer-motion";
import { useRef } from "react";

/**
 * Custom animated vector story graphics inspired by Kerny.io's `.problem-tangle`
 * and `.problem-metric-drop` SVG storytelling illustrations.
 */
export function ProblemGraphic({ variant }: { variant: "tangle" | "score" | "audit" }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-40px" });
  const prefersReduced = useReducedMotion();

  if (variant === "tangle") {
    return (
      <div ref={ref} className="mb-6 flex h-16 w-20 items-center justify-center rounded-2xl border border-[#e7e9f0] bg-[#fafafc] p-2.5">
        <svg viewBox="0 0 72 48" className="h-full w-full" aria-hidden>
          <path
            d="M 6 38 C 18 10, 26 42, 34 20 C 42 4, 52 38, 66 12"
            fill="none"
            stroke="#e2e5ef"
            strokeWidth="2.5"
            strokeLinecap="round"
          />
          <motion.path
            d="M 6 38 C 18 10, 26 42, 34 20 C 42 4, 52 38, 66 12"
            fill="none"
            stroke="#014251"
            strokeWidth="2.5"
            strokeLinecap="round"
            initial={{ pathLength: prefersReduced ? 1 : 0 }}
            animate={inView ? { pathLength: 1 } : {}}
            transition={{ duration: 1.05, ease: [0.16, 1, 0.3, 1] }}
          />
          <circle cx="66" cy="12" r="3.5" fill="#0d9488" />
        </svg>
      </div>
    );
  }

  if (variant === "score") {
    return (
      <div ref={ref} className="mb-6 flex h-16 w-20 items-end gap-1.5 rounded-2xl border border-[#e7e9f0] bg-[#fafafc] p-3">
        {[42, 74, 56, 92].map((h, i) => (
          <motion.div
            key={i}
            initial={{ height: prefersReduced ? `${h}%` : "18%" }}
            animate={inView ? { height: `${h}%` } : {}}
            transition={{ duration: 0.7, delay: i * 0.09, ease: [0.16, 1, 0.3, 1] }}
            className={`flex-1 rounded-sm ${i === 3 ? "bg-[#014251]" : "bg-[#d6dbe8]"}`}
          />
        ))}
      </div>
    );
  }

  return (
    <div ref={ref} className="mb-6 flex h-16 w-20 flex-col justify-center gap-1.5 rounded-2xl border border-[#e7e9f0] bg-[#fafafc] p-3">
      {[
        { w: "90%", c: "bg-[#014251]" },
        { w: "68%", c: "bg-[#0d9488]" },
        { w: "80%", c: "bg-[#cfd5e3]" },
      ].map((row, i) => (
        <motion.div
          key={i}
          initial={{ scaleX: prefersReduced ? 1 : 0 }}
          animate={inView ? { scaleX: 1 } : {}}
          transition={{ duration: 0.65, delay: i * 0.1, ease: [0.16, 1, 0.3, 1] }}
          style={{ width: row.w, transformOrigin: "left" }}
          className={`h-2 rounded-full ${row.c}`}
        />
      ))}
    </div>
  );
}
