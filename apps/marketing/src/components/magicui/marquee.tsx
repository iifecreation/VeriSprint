"use client";

import { useState, type ReactNode } from "react";
import { Pause, Play } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * Infinite horizontal marquee with hover pause and an explicit Pause/Play
 * control (WCAG 2.2.2 Pause, Stop, Hide).
 */
export function Marquee({
  children,
  className,
  durationSeconds = 30,
  pauseOnHover = true,
  reverse = false,
  showControls = true,
}: {
  children: ReactNode;
  className?: string;
  durationSeconds?: number;
  pauseOnHover?: boolean;
  reverse?: boolean;
  showControls?: boolean;
}) {
  const [paused, setPaused] = useState(false);

  return (
    <div className="relative">
      <div
        className={cn(
          "group flex w-full overflow-hidden [mask-image:linear-gradient(to_right,transparent,white_10%,white_90%,transparent)]",
          className,
        )}
      >
        {[0, 1].map((copy) => (
          <div
            key={copy}
            aria-hidden={copy === 1}
            className={cn(
              "flex shrink-0 animate-marquee-scroll items-center justify-around gap-12 pr-12",
              reverse && "[animation-direction:reverse]",
              pauseOnHover && "group-hover:[animation-play-state:paused]",
              paused && "[animation-play-state:paused]",
            )}
            style={{ "--marquee-duration": `${durationSeconds}s` } as React.CSSProperties}
          >
            {children}
          </div>
        ))}
      </div>
      {showControls && (
        <div className="mt-4 flex justify-center">
          <button
            type="button"
            onClick={() => setPaused((p) => !p)}
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-strong)] bg-white px-3 py-1 text-[11px] font-mono text-[var(--text-dim)] shadow-xs transition-colors hover:border-[#014251]/40 hover:text-[var(--foreground)]"
          >
            {paused ? <Play className="h-3 w-3" aria-hidden /> : <Pause className="h-3 w-3" aria-hidden />}
            <span>{paused ? "Play integrations ticker" : "Pause integrations ticker"}</span>
          </button>
        </div>
      )}
    </div>
  );
}
