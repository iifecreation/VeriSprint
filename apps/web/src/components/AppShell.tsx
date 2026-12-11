"use client";

import type { ReactNode } from "react";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import { NAV_GROUPS, Sidebar } from "./Sidebar";
import { TrialBanner } from "./TrialBanner";
import { NetworkBanner } from "./NetworkBanner";
import { CookieConsent } from "./CookieConsent";
import { CommandPalette } from "./CommandPalette";

const HIDDEN_PREFIXES = ["/portal/", "/login", "/auth/callback", "/accept-invite", "/reset-password", "/forgot-password", "/subscribe", "/client"];

function resolveBreadcrumb(pathname: string | null): { group: string; label: string } | null {
  if (!pathname) return null;
  for (const group of NAV_GROUPS) {
    for (const link of group.links) {
      if (pathname === link.href || pathname.startsWith(link.href + "/")) {
        return { group: group.label, label: link.label };
      }
    }
  }
  return null;
}

/** Single source of truth for chrome visibility across the product app. */
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const showChrome = !(pathname && HIDDEN_PREFIXES.some((prefix) => pathname.startsWith(prefix)));
  const crumb = showChrome ? resolveBreadcrumb(pathname) : null;

  return (
    <>
      {showChrome && <Sidebar />}
      <main className={`min-h-screen min-w-0 ${showChrome ? "bg-studio-grid lg:pl-64" : ""}`}>
        <NetworkBanner />
        {showChrome && <TrialBanner />}
        {showChrome && (
          <div className="hidden h-14 items-center justify-between border-b border-[var(--line)] bg-white/80 px-6 backdrop-blur-md lg:flex">
            <div className="flex items-center gap-2 text-xs">
              <span className="font-mono uppercase tracking-[0.14em] text-[var(--text-dim)]">
                {crumb?.group ?? "Workspace"}
              </span>
              {crumb && (
                <>
                  <span className="text-[var(--line-strong)]">/</span>
                  <span className="font-semibold text-[var(--foreground)]">{crumb.label}</span>
                </>
              )}
            </div>
            <div className="flex items-center gap-3">
              <CommandPalette />
              <div className="flex items-center gap-2 rounded-full border border-[#cde0e4] bg-[#eef5f6]/75 px-3 py-1 font-mono text-[11px] font-medium text-[#014251]">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" aria-hidden />
                <span>Verification engine online</span>
              </div>
            </div>
          </div>
        )}
        <motion.div
          key={pathname}
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.16, ease: [0.21, 0.47, 0.32, 0.98] }}
        >
          {children}
        </motion.div>
      </main>
      <CookieConsent />
    </>
  );
}
