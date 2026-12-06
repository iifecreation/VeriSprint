"use client";

import { useEffect, useRef, useState } from "react";
import { animate, motion, useInView, useReducedMotion } from "framer-motion";

const EASE_OUT_EXPO: [number, number, number, number] = [0.16, 1, 0.3, 1];

/**
 * Word-by-word 3D perspective entrance inspired by Kerny's `heading-word-reveal`
 * and Oxnod's GSAP SplitText choreography. Keeps accessibility clean with an
 * explicit `aria-label` on the heading when split and falls back cleanly under
 * `prefers-reduced-motion`.
 */
export function KineticHeading({
  text,
  accentText,
  as: Tag = "h2",
  className = "",
  accentClassName = "bg-gradient-to-r from-[#5ed0dc] via-[#4fb8c4] to-[#34d399] bg-clip-text text-transparent",
  immediate = false,
  delay = 0,
}: {
  text: string;
  accentText?: string;
  as?: "h1" | "h2" | "h3";
  className?: string;
  accentClassName?: string;
  immediate?: boolean;
  delay?: number;
}) {
  const prefersReduced = useReducedMotion();
  const fullText = accentText ? `${text} ${accentText}` : text;

  if (prefersReduced) {
    return (
      <Tag className={className}>
        {text}
        {accentText && (
          <>
            {" "}
            <span className={accentClassName}>{accentText}</span>
          </>
        )}
      </Tag>
    );
  }

  const baseWords = text.trim().split(/\s+/).filter(Boolean);
  const accentWords = accentText ? accentText.trim().split(/\s+/).filter(Boolean) : [];

  const renderWord = (word: string, idx: number, isAccent: boolean) => {
    const wordDelay = delay + idx * 0.038;
    const motionProps = immediate
      ? {
          initial: { opacity: 0, y: 18, rotateX: 32 },
          animate: { opacity: 1, y: 0, rotateX: 0 },
        }
      : {
          initial: { opacity: 0, y: 18, rotateX: 32 },
          whileInView: { opacity: 1, y: 0, rotateX: 0 },
          viewport: { once: true, margin: "-40px" },
        };

    return (
      <span
        key={`${isAccent ? "a" : "b"}-${idx}-${word}`}
        className="inline-block [perspective:600px] align-baseline"
        aria-hidden="true"
      >
        <motion.span
          {...motionProps}
          transition={{ duration: 0.56, delay: wordDelay, ease: EASE_OUT_EXPO }}
          className={`inline-block origin-bottom will-change-transform ${isAccent ? accentClassName : ""}`}
        >
          {word}
        </motion.span>
        <span>&nbsp;</span>
      </span>
    );
  };

  return (
    <Tag aria-label={fullText} className={className}>
      {baseWords.map((w, i) => renderWord(w, i, false))}
      {accentWords.map((w, i) => renderWord(w, baseWords.length + i, true))}
    </Tag>
  );
}

/**
 * Smooth viewport-triggered numerical count-up using Framer Motion's `animate`
 * so KPI numbers tick alive once scrolled into view.
 */
export function AnimatedMetric({
  value,
  prefix = "",
  suffix = "",
  decimals = 0,
  className = "",
}: {
  value: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  className?: string;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const isInView = useInView(ref, { once: true, margin: "-40px" });
  const prefersReduced = useReducedMotion();
  const [display, setDisplay] = useState(() => (prefersReduced ? value.toFixed(decimals) : "0"));

  useEffect(() => {
    if (!isInView) return;
    if (prefersReduced) {
      queueMicrotask(() => setDisplay(value.toFixed(decimals)));
      return;
    }

    const controls = animate(0, value, {
      duration: 1.15,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (latest) => {
        setDisplay(decimals > 0 ? latest.toFixed(decimals) : Math.round(latest).toLocaleString());
      },
    });
    return () => controls.stop();
  }, [isInView, value, decimals, prefersReduced]);

  return (
    <span ref={ref} className={`tabular-nums ${className}`}>
      {prefix}
      {display}
      {suffix}
    </span>
  );
}
