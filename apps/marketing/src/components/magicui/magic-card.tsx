"use client";

import React, { useCallback, useRef } from "react";
import { motion, useMotionTemplate, useMotionValue, useReducedMotion } from "framer-motion";
import { cn } from "@/lib/utils";

export interface MagicCardProps extends React.HTMLAttributes<HTMLDivElement> {
  gradientSize?: number;
  gradientColor?: string;
  gradientOpacity?: number;
  className?: string;
  children: React.ReactNode;
}

/**
 * Tactile obsidian card with dual-layer pointer spotlight (inner wash + luminous
 * specular border rim) inspired by Kerny / Oxnod hover physics.
 */
export function MagicCard({
  children,
  className,
  gradientSize = 280,
  gradientColor = "#5ed0dc",
  gradientOpacity = 0.16,
  ...props
}: MagicCardProps) {
  const cardRef = useRef<HTMLDivElement>(null);
  const prefersReduced = useReducedMotion();
  const mouseX = useMotionValue(-gradientSize);
  const mouseY = useMotionValue(-gradientSize);

  const handleMouseMove = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (prefersReduced || !cardRef.current) return;
      const { left, top } = cardRef.current.getBoundingClientRect();
      mouseX.set(e.clientX - left);
      mouseY.set(e.clientY - top);
    },
    [mouseX, mouseY, prefersReduced],
  );

  const handleMouseLeave = useCallback(() => {
    mouseX.set(-gradientSize);
    mouseY.set(-gradientSize);
  }, [mouseX, mouseY, gradientSize]);

  const borderSpotlight = useMotionTemplate`
    radial-gradient(${gradientSize * 0.85}px circle at ${mouseX}px ${mouseY}px,
    rgba(94, 208, 220, 0.42),
    transparent 80%)
  `;

  const innerSpotlight = useMotionTemplate`
    radial-gradient(${gradientSize}px circle at ${mouseX}px ${mouseY}px,
    ${gradientColor},
    transparent 100%)
  `;

  return (
    <div
      ref={cardRef}
      onPointerMove={handleMouseMove}
      onPointerLeave={handleMouseLeave}
      className={cn(
        "group relative flex h-full w-full overflow-hidden rounded-2xl border border-[var(--line)] bg-[linear-gradient(180deg,rgba(16,28,32,0.88)_0%,rgba(9,16,19,0.94)_100%)] shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_16px_44px_-18px_rgba(0,0,0,0.82)] transition-all duration-300 hover:-translate-y-1 hover:border-[var(--accent-neon)]/40 hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.14),0_24px_54px_-16px_rgba(79,184,196,0.22)]",
        className,
      )}
      {...props}
    >
      {/* Top specular shimmer line */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-8 top-0 h-px bg-gradient-to-r from-transparent via-[var(--accent-neon)]/35 to-transparent opacity-40 transition-opacity duration-300 group-hover:opacity-100"
      />
      {/* Border highlight follower */}
      {!prefersReduced && (
        <motion.div
          aria-hidden
          className="pointer-events-none absolute inset-0 rounded-2xl p-[1px] opacity-0 transition-opacity duration-300 group-hover:opacity-100 [mask:linear-gradient(#fff_0_0)_content-box,linear-gradient(#fff_0_0)] [mask-composite:exclude]"
          style={{ background: borderSpotlight }}
        />
      )}
      <div className="relative z-10 w-full p-8">{children}</div>
      {!prefersReduced && (
        <motion.div
          aria-hidden
          className="pointer-events-none absolute -inset-px rounded-2xl opacity-0 transition-opacity duration-300 group-hover:opacity-100"
          style={{
            background: innerSpotlight,
            opacity: gradientOpacity,
          }}
        />
      )}
    </div>
  );
}
