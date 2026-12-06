"use client";

import React, { useCallback, useRef } from "react";
import { motion, useMotionTemplate, useMotionValue } from "framer-motion";
import { cn } from "@/lib/utils";

export interface MagicCardProps extends React.HTMLAttributes<HTMLDivElement> {
  gradientSize?: number;
  gradientColor?: string;
  gradientOpacity?: number;
  className?: string;
  children: React.ReactNode;
}

export function MagicCard({
  children,
  className,
  gradientSize = 260,
  gradientColor = "#4fb8c4",
  gradientOpacity = 0.16,
  ...props
}: MagicCardProps) {
  const cardRef = useRef<HTMLDivElement>(null);
  const mouseX = useMotionValue(-gradientSize);
  const mouseY = useMotionValue(-gradientSize);

  const handleMouseMove = useCallback(
    (e: React.MouseEvent<HTMLDivElement>) => {
      if (cardRef.current) {
        const { left, top } = cardRef.current.getBoundingClientRect();
        mouseX.set(e.clientX - left);
        mouseY.set(e.clientY - top);
      }
    },
    [mouseX, mouseY],
  );

  const handleMouseLeave = useCallback(() => {
    mouseX.set(-gradientSize);
    mouseY.set(-gradientSize);
  }, [mouseX, mouseY, gradientSize]);

  return (
    <div
      ref={cardRef}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className={cn(
        "group relative flex h-full w-full overflow-hidden rounded-2xl border border-[var(--line)] bg-[linear-gradient(180deg,rgba(16,28,32,0.86)_0%,rgba(9,16,19,0.92)_100%)] shadow-[inset_0_1px_0_rgba(255,255,255,0.06),0_12px_36px_-16px_rgba(0,0,0,0.75)] transition-all duration-300 hover:-translate-y-0.5 hover:border-[var(--accent-neon)]/35 hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.12),0_20px_48px_-16px_rgba(79,184,196,0.18)]",
        className,
      )}
      {...props}
    >
      <div className="relative z-10 w-full p-8">{children}</div>
      <motion.div
        className="pointer-events-none absolute -inset-px rounded-2xl opacity-0 transition-opacity duration-300 group-hover:opacity-100"
        style={{
          background: useMotionTemplate`
            radial-gradient(${gradientSize}px circle at ${mouseX}px ${mouseY}px,
            ${gradientColor},
            transparent 100%)
          `,
          opacity: gradientOpacity,
        }}
      />
    </div>
  );
}
