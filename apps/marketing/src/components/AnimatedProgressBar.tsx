"use client";

import { motion, useInView, useReducedMotion } from "framer-motion";
import { useRef } from "react";

/**
 * Viewport-triggered smooth bar fill so bento metric bars visibly animate
 * alive as the visitor scrolls through capability cards.
 */
export function AnimatedProgressBar({
  progress,
  className = "from-[#4fb8c4] to-[#34d399]",
}: {
  progress: number;
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const isInView = useInView(ref, { once: true, margin: "-40px" });
  const prefersReduced = useReducedMotion();

  return (
    <div ref={ref} className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-white/10">
      <motion.div
        initial={{ scaleX: prefersReduced ? progress / 100 : 0 }}
        animate={{ scaleX: isInView ? progress / 100 : 0 }}
        transition={{ duration: 0.95, ease: [0.16, 1, 0.3, 1] }}
        style={{ transformOrigin: "left center" }}
        className={`h-full w-full rounded-full bg-gradient-to-r ${className}`}
      />
    </div>
  );
}
