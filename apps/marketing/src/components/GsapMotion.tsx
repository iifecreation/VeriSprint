"use client";

import { useLayoutEffect, useRef, type ReactNode } from "react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ScrambleTextPlugin } from "gsap/ScrambleTextPlugin";
import { DrawSVGPlugin } from "gsap/DrawSVGPlugin";

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Scrubbed GSAP ScrollTrigger depth container for studio renders and
 * editorial artwork — applies a smooth mask wipe on entrance plus continuous
 * scroll-linked vertical parallax & subtle scale settlement.
 */
export function GsapParallaxFrame({
  children,
  className = "",
  scrubShift = 6,
}: {
  children: ReactNode;
  className?: string;
  scrubShift?: number;
}) {
  const outerRef = useRef<HTMLDivElement>(null);
  const innerRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (prefersReducedMotion()) return;
    gsap.registerPlugin(ScrollTrigger);

    const ctx = gsap.context(() => {
      if (!outerRef.current || !innerRef.current) return;

      const reveal = gsap.fromTo(
        outerRef.current,
        { clipPath: "inset(8% 0% 0% 0% round 24px)", opacity: 0.85 },
        {
          clipPath: "inset(0% 0% 0% 0% round 24px)",
          opacity: 1,
          duration: 0.9,
          ease: "power3.out",
          scrollTrigger: {
            trigger: outerRef.current,
            start: "top 92%",
            once: true,
          },
        }
      );

      gsap.fromTo(
        innerRef.current,
        { yPercent: -scrubShift, scale: 1.07 },
        {
          yPercent: scrubShift,
          scale: 1,
          ease: "none",
          scrollTrigger: {
            trigger: outerRef.current,
            start: "top bottom",
            end: "bottom top",
            scrub: 0.6,
          },
        }
      );

      const snapIfHidden = () => {
        if (document.hidden) reveal.progress(1);
      };
      document.addEventListener("visibilitychange", snapIfHidden);
      snapIfHidden();

      return () => {
        document.removeEventListener("visibilitychange", snapIfHidden);
      };
    }, outerRef);

    return () => ctx.revert();
  }, [scrubShift]);

  return (
    <div ref={outerRef} className={`overflow-hidden ${className}`}>
      <div ref={innerRef} className="will-change-transform">
        {children}
      </div>
    </div>
  );
}

/**
 * Staggered 3D GSAP ScrollTrigger wave for studio feature cards, KPIs, and
 * proof items — settles cleanly even if opened in a background browser tab.
 */
export function GsapCascadeGrid({
  children,
  className = "",
  stagger = 0.08,
}: {
  children: ReactNode;
  className?: string;
  stagger?: number;
}) {
  const containerRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (prefersReducedMotion()) return;
    gsap.registerPlugin(ScrollTrigger);

    const ctx = gsap.context(() => {
      const container = containerRef.current;
      if (!container) return;
      const items = Array.from(container.children) as HTMLElement[];
      if (items.length === 0) return;

      const tween = gsap.fromTo(
        items,
        { opacity: 0, y: 28, scale: 0.97 },
        {
          opacity: 1,
          y: 0,
          scale: 1,
          duration: 0.72,
          stagger,
          ease: "power3.out",
          clearProps: "transform",
          scrollTrigger: {
            trigger: container,
            start: "top 88%",
            once: true,
          },
        }
      );

      const snapIfHidden = () => {
        if (document.hidden) tween.progress(1);
      };
      document.addEventListener("visibilitychange", snapIfHidden);
      snapIfHidden();

      return () => {
        document.removeEventListener("visibilitychange", snapIfHidden);
      };
    }, containerRef);

    return () => ctx.revert();
  }, [stagger]);

  return (
    <div ref={containerRef} className={className}>
      {children}
    </div>
  );
}

/**
 * Monospaced technical chip powered by GSAP's ScrambleTextPlugin — decodes on
 * viewport entrance and subtly re-scrambles on pointer hover.
 */
export function GsapScrambleBadge({
  text,
  className = "",
}: {
  text: string;
  className?: string;
}) {
  const textRef = useRef<HTMLSpanElement>(null);

  useLayoutEffect(() => {
    if (prefersReducedMotion()) return;
    gsap.registerPlugin(ScrollTrigger, ScrambleTextPlugin);

    const ctx = gsap.context(() => {
      if (!textRef.current) return;

      gsap.fromTo(
        textRef.current,
        { opacity: 0.65 },
        {
          opacity: 1,
          duration: 0.85,
          scrambleText: {
            text,
            chars: "01ABCDEF#_-",
            revealDelay: 0.12,
            speed: 0.55,
          },
          ease: "power2.out",
          scrollTrigger: {
            trigger: textRef.current,
            start: "top 95%",
            once: true,
          },
        }
      );
    }, textRef);

    return () => ctx.revert();
  }, [text]);

  const handleHover = () => {
    if (prefersReducedMotion() || !textRef.current) return;
    gsap.registerPlugin(ScrambleTextPlugin);
    gsap.to(textRef.current, {
      duration: 0.55,
      scrambleText: {
        text,
        chars: "01ABCDEF#_-",
        speed: 0.65,
      },
      ease: "power2.out",
      overwrite: "auto",
    });
  };

  return (
    <span ref={textRef} onMouseEnter={handleHover} className={className}>
      {text}
    </span>
  );
}

/**
 * GSAP DrawSVG + ScrollTrigger scrubbed pipeline telemetry trace strip.
 * Continuously draws vector circuit rails as the user scrolls past the section.
 */
export function GsapTelemetrySignal({
  stages,
  title = "Live Pipeline Circuit",
  caption = "Scroll-linked verification trace",
}: {
  stages: readonly { code: string; label: string; detail: string }[];
  title?: string;
  caption?: string;
}) {
  const rootRef = useRef<HTMLDivElement>(null);
  const pathRef = useRef<SVGPathElement>(null);
  const nodesRef = useRef<(HTMLDivElement | null)[]>([]);

  useLayoutEffect(() => {
    if (prefersReducedMotion()) return;
    gsap.registerPlugin(ScrollTrigger, DrawSVGPlugin);

    const ctx = gsap.context(() => {
      if (!rootRef.current || !pathRef.current) return;

      gsap.fromTo(
        pathRef.current,
        { drawSVG: "0%" },
        {
          drawSVG: "100%",
          ease: "none",
          scrollTrigger: {
            trigger: rootRef.current,
            start: "top 82%",
            end: "bottom 42%",
            scrub: 0.5,
          },
        }
      );

      nodesRef.current.forEach((node, index) => {
        if (!node) return;
        gsap.fromTo(
          node,
          { y: 18, opacity: 0.55, borderColor: "#e7e9f0" },
          {
            y: 0,
            opacity: 1,
            borderColor: "#014251",
            duration: 0.5,
            delay: index * 0.08,
            ease: "power2.out",
            scrollTrigger: {
              trigger: rootRef.current,
              start: "top 75%",
              once: true,
            },
          }
        );
      });
    }, rootRef);

    return () => ctx.revert();
  }, [stages.length]);

  return (
    <div ref={rootRef} className="studio-card relative overflow-hidden rounded-3xl p-6 sm:p-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--line)] pb-4">
        <span className="font-mono text-xs font-bold uppercase tracking-widest text-[#014251]">{title}</span>
        <span className="font-mono text-[11px] text-[var(--text-dim)]">{caption}</span>
      </div>

      {/* DrawSVG animated signal trace */}
      <div className="relative mb-3 hidden md:block">
        <svg viewBox="0 0 900 32" className="h-6 w-full" aria-hidden>
          <path d="M 36 16 L 864 16" stroke="#e2e6f0" strokeWidth="2.5" strokeLinecap="round" fill="none" />
          <path
            ref={pathRef}
            d="M 36 16 L 864 16"
            stroke="#014251"
            strokeWidth="3"
            strokeLinecap="round"
            fill="none"
          />
        </svg>
      </div>

      <div className="grid gap-4 md:grid-cols-4">
        {stages.map((s, i) => (
          <div
            key={s.code}
            ref={(el) => {
              nodesRef.current[i] = el;
            }}
            className="rounded-2xl border border-[#e7e9f0] bg-[#fafafc] p-4 transition-colors"
          >
            <div className="mb-2 flex items-center justify-between">
              <GsapScrambleBadge
                text={s.code}
                className="rounded-md bg-[#014251] px-2 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-white"
              />
              <span className="h-2 w-2 rounded-full bg-[#0d9488]" aria-hidden />
            </div>
            <h4 className="text-sm font-bold text-[#111111]">{s.label}</h4>
            <p className="mt-1 text-xs leading-relaxed text-[var(--text-muted)]">{s.detail}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

/**
 * GSAP ScrollTrigger horizontal progress fill — animates scaleX from 0 to 1
 * on viewport entry while respecting reduced motion and background tabs.
 */
export function GsapBarFill({
  className = "",
  widthPct,
  delay = 0,
  title,
}: {
  className?: string;
  widthPct: string;
  delay?: number;
  title?: string;
}) {
  const barRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (prefersReducedMotion()) return;
    gsap.registerPlugin(ScrollTrigger);

    const ctx = gsap.context(() => {
      if (!barRef.current) return;
      const tween = gsap.fromTo(
        barRef.current,
        { scaleX: 0 },
        {
          scaleX: 1,
          duration: 0.85,
          delay,
          ease: "power3.out",
          transformOrigin: "left center",
          scrollTrigger: {
            trigger: barRef.current,
            start: "top 92%",
            once: true,
          },
        }
      );

      const snapIfHidden = () => {
        if (document.hidden) tween.progress(1);
      };
      document.addEventListener("visibilitychange", snapIfHidden);
      snapIfHidden();

      return () => document.removeEventListener("visibilitychange", snapIfHidden);
    }, barRef);

    return () => ctx.revert();
  }, [delay]);

  return (
    <div
      ref={barRef}
      title={title}
      style={{ width: widthPct, transformOrigin: "left center" }}
      className={`h-full ${className}`}
    />
  );
}

/**
 * Animated radial gauge built with GSAP DrawSVGPlugin + ScrollTrigger.
 */
export function GsapConfidenceRing({
  score,
  size = 56,
}: {
  score: number;
  size?: number;
}) {
  const ringRef = useRef<SVGCircleElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (prefersReducedMotion()) return;
    gsap.registerPlugin(ScrollTrigger, DrawSVGPlugin);

    const ctx = gsap.context(() => {
      if (!ringRef.current || !rootRef.current) return;
      const clamped = Math.max(0, Math.min(100, score));
      const tween = gsap.fromTo(
        ringRef.current,
        { drawSVG: "0%" },
        {
          drawSVG: `0% ${clamped}%`,
          duration: 1.05,
          ease: "power3.out",
          scrollTrigger: {
            trigger: rootRef.current,
            start: "top 90%",
            once: true,
          },
        }
      );

      const snapIfHidden = () => {
        if (document.hidden) tween.progress(1);
      };
      document.addEventListener("visibilitychange", snapIfHidden);
      snapIfHidden();

      return () => document.removeEventListener("visibilitychange", snapIfHidden);
    }, rootRef);

    return () => ctx.revert();
  }, [score]);

  return (
    <div ref={rootRef} className="relative shrink-0" style={{ width: size, height: size }}>
      <svg viewBox="0 0 36 36" className="h-full w-full -rotate-90" aria-hidden>
        <circle cx="18" cy="18" r="14" fill="none" stroke="#e2e6f0" strokeWidth="3.2" />
        <circle
          ref={ringRef}
          cx="18"
          cy="18"
          r="14"
          fill="none"
          stroke="#014251"
          strokeWidth="3.2"
          strokeLinecap="round"
        />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center font-mono text-xs font-bold text-[#014251]">
        {score}%
      </span>
    </div>
  );
}

