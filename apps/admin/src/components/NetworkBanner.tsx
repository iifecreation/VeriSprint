"use client";

import { useEffect, useState } from "react";
import { WifiOff, Wifi } from "lucide-react";

export function NetworkBanner() {
  const [online, setOnline] = useState(true);
  const [justReconnected, setJustReconnected] = useState(false);

  useEffect(() => {
    if (typeof navigator !== "undefined" && navigator.onLine === false) {
      queueMicrotask(() => setOnline(false));
    }

    let timer: ReturnType<typeof setTimeout> | null = null;

    function handleOffline() {
      if (timer) clearTimeout(timer);
      setOnline(false);
      setJustReconnected(false);
    }

    function handleOnline() {
      setOnline(true);
      setJustReconnected(true);
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => setJustReconnected(false), 3500);
    }

    window.addEventListener("offline", handleOffline);
    window.addEventListener("online", handleOnline);
    return () => {
      if (timer) clearTimeout(timer);
      window.removeEventListener("offline", handleOffline);
      window.removeEventListener("online", handleOnline);
    };
  }, []);

  if (online && !justReconnected) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className={`animate-fade-in-up border-b px-4 py-2 text-xs font-medium ${
        online
          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
          : "border-amber-200 bg-amber-50 text-amber-900"
      }`}
    >
      <div className="mx-auto flex max-w-7xl items-center justify-center gap-2">
        {online ? (
          <>
            <Wifi className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
            <span>Back online — operator telemetry synced.</span>
          </>
        ) : (
          <>
            <WifiOff className="h-3.5 w-3.5 text-amber-700" aria-hidden="true" />
            <span>You are offline. Operator console mutations and live metrics will pause until reconnected.</span>
          </>
        )}
      </div>
    </div>
  );
}
