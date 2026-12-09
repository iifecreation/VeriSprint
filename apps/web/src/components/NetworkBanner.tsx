"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";

/**
 * Real-time browser network connection bar (`online` / `offline`) so
 * operators and developers immediately see when requests are paused offline
 * and get a non-intrusive reconnection confirmation when connectivity returns.
 */
export function NetworkBanner() {
  const [status, setStatus] = useState<"online" | "offline" | "reconnected">("online");

  useEffect(() => {
    if (typeof window === "undefined") return;

    const handleOffline = () => setStatus("offline");
    let timer: ReturnType<typeof setTimeout> | null = null;
    const handleOnline = () => {
      setStatus("reconnected");
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => setStatus("online"), 3500);
    };

    if (window.navigator && window.navigator.onLine === false) {
      queueMicrotask(() => setStatus("offline"));
    }

    window.addEventListener("offline", handleOffline);
    window.addEventListener("online", handleOnline);

    return () => {
      if (timer) clearTimeout(timer);
      window.removeEventListener("offline", handleOffline);
      window.removeEventListener("online", handleOnline);
    };
  }, []);

  return (
    <AnimatePresence>
      {status !== "online" && (
        <motion.div
          role="status"
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: "auto", opacity: 1 }}
          exit={{ height: 0, opacity: 0 }}
          transition={{ duration: 0.22 }}
          className={`overflow-hidden border-b px-4 py-2 text-center text-xs font-semibold ${
            status === "offline"
              ? "border-amber-200 bg-amber-50 text-amber-900"
              : "border-emerald-200 bg-emerald-50 text-emerald-800"
          }`}
        >
          <span className="inline-flex items-center gap-2">
            <span
              className={`h-2 w-2 rounded-full ${
                status === "offline" ? "bg-amber-600 animate-pulse" : "bg-emerald-600"
              }`}
              aria-hidden
            />
            {status === "offline"
              ? "You appear to be offline — changes and API refreshes are paused until connection returns."
              : "Back online — connection restored."}
          </span>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
