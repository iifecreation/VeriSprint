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
 * Tactile studio paper card with clean Swiss borders and subtle pointer sheen —
 * zero AI dark-neon glow slop.
 */
export function MagicCard({
  children,
  className,
  gradientSize = 260,
  gradientColor = "rgba(1, 66, 81, 0.06)",
  gradientOpacity = 1,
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

  const innerSheen = useMotionTemplate`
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
        "group relative flex h-full w-full overflow-hidden rounded-3xl border border-[var(--line)] bg-white shadow-[0_2px_8px_rgba(170,169,193,0.1),0_16px_36px_-14px_rgba(170,169,193,0.2)] transition-all duration-300 hover:-translate-y-1 hover:border-[#cfd4e2] hover:shadow-[0_20px_48px_-14px_rgba(17,24,39,0.1)]",
        className,
      )}
      {...props}
    >
      <div className="relative z-10 w-full p-8">{children}</div>
      {!prefersReduced && (
        <motion.div
          aria-hidden
          className="pointer-events-none absolute -inset-px rounded-3xl opacity-0 transition-opacity duration-300 group-hover:opacity-100"
          style={{
            background: innerSheen,
            opacity: gradientOpacity,
          }}
        />
      )}
    </div>
  );
}
