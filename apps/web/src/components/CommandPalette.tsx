"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Command, CreditCard, Search, X } from "lucide-react";
import { NAV_GROUPS, OPTIONAL_NAV_GROUP } from "./Sidebar";
import { isNavLinkVisible, useModuleFlags } from "@/lib/moduleFlags";
import { decodeAccessTokenClaims, isWorkspaceAdminRole } from "@/lib/auth";

const ROUTE_KEYWORDS: Record<string, string> = {
  "/dashboard": "overview telemetry commits prs flags confidence verification hub",
  "/assurance": "requirements prd spec audit coverage verify gaps implementation",
  "/dev": "queue my work engineer pull requests",
  "/sprints": "burndown velocity forecast planning capacity deliverables",
  "/insights": "dora cycle time lead time rework risk radar goals flow",
  "/analytics": "capex opex allocation value stream changelog ai provenance",
  "/multi-repo": "monorepo cross repo graph",
  "/reviewers": "pr autoroute reviewer suggestions github",
  "/chat": "ask codebase rag ai citations",
  "/standup": "async daily slack draft",
  "/orphan-commits": "unlinked commits ticket attribution",
  "/accuracy": "calibration estimation historical",
  "/onboarding": "setup onboarding getting started connect import",
  "/team": "pulse survey working agreements devex",
  "/roi": "time saved dollars async standup",
  "/reports": "investor update client portal export",
  "/billing": "subscription plan stripe paystack invoice trial",
  "/audit": "compliance log csv trail",
  "/settings": "jira linear slack sso scim mcp token hourly rate",
};

export function CommandPalette() {
  const router = useRouter();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [role, setRole] = useState<string | null>(null);
  const flags = useModuleFlags();

  function openPalette() {
    setRole(decodeAccessTokenClaims()?.role ?? null);
    setQuery("");
    setSelectedIndex(0);
    dialogRef.current?.showModal();
    requestAnimationFrame(() => inputRef.current?.focus());
  }

  function closePalette() {
    dialogRef.current?.close();
  }

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (dialogRef.current?.open) {
          closePalette();
        } else {
          openPalette();
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const items = useMemo(() => {
    const all = [...NAV_GROUPS, OPTIONAL_NAV_GROUP].flatMap((group) =>
      group.links
        .filter((link) => !link.roles || (role && link.roles.includes(role)))
        .filter((link) => isNavLinkVisible(link.href, flags))
        .map((link) => ({
          ...link,
          group: group.label,
        })),
    );
    const hasBilling = all.some((i) => i.href === "/billing");
    if (!hasBilling && isWorkspaceAdminRole(role)) {
      all.push({ href: "/billing", label: "Billing", icon: CreditCard, group: "Admin" });
    }
    const q = query.trim().toLowerCase();
    if (!q) return all;
    return all.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q) ||
        item.href.toLowerCase().includes(q) ||
        (ROUTE_KEYWORDS[item.href] ?? "").includes(q),
    );
  }, [query, role, flags]);

  function navigateTo(href: string) {
    closePalette();
    router.push(href);
  }

  function handleInputKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((prev) => (items.length > 0 ? (prev + 1) % items.length : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((prev) => (items.length > 0 ? (prev - 1 + items.length) % items.length : 0));
    } else if (e.key === "Enter" && items[selectedIndex]) {
      e.preventDefault();
      navigateTo(items[selectedIndex].href);
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={openPalette}
        className="inline-flex h-8 items-center gap-2 rounded-xl border border-[var(--line-strong)] bg-white px-3 text-xs font-medium text-[var(--text-muted)] shadow-2xs transition-colors hover:border-[#cde0e4] hover:text-[var(--foreground)] cursor-pointer"
        aria-keyshortcuts="Meta+K Control+K"
      >
        <Search className="h-3.5 w-3.5 text-[var(--text-dim)]" aria-hidden />
        <span>Quick jump…</span>
        <kbd aria-hidden className="hidden items-center gap-0.5 rounded-md border border-[var(--line)] bg-[#fafbfd] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--text-dim)] sm:inline-flex">
          <Command className="h-2.5 w-2.5" aria-hidden />K
        </kbd>
      </button>

      <dialog
        ref={dialogRef}
        aria-labelledby="cmd-palette-title"
        onClick={(e) => {
          if (e.target === dialogRef.current) closePalette();
        }}
        className="m-auto w-[min(92vw,34rem)] rounded-2xl border border-[var(--line-strong)] bg-white p-0 text-[var(--foreground)] shadow-2xl"
      >
        <h2 id="cmd-palette-title" className="sr-only">
          Quick workspace navigation
        </h2>
        <div className="flex items-center gap-2.5 border-b border-[var(--line)] px-4 py-3">
          <Search className="h-4 w-4 shrink-0 text-[#014251]" aria-hidden />
          <input
            ref={inputRef}
            type="search"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
            onKeyDown={handleInputKeyDown}
            placeholder="Jump to a dashboard page, tool, or report…"
            className="w-full bg-transparent text-sm text-[var(--foreground)] placeholder:text-[var(--text-dim)] focus:outline-none"
          />
          <button
            type="button"
            onClick={closePalette}
            aria-label="Close quick navigation"
            className="rounded-lg p-1 text-[var(--text-dim)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)] cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto p-2">
          {items.length === 0 ? (
            <p className="px-3 py-8 text-center text-xs text-[var(--text-dim)]">No matching workspace views.</p>
          ) : (
            <ul className="space-y-0.5">
              {items.map((item, idx) => {
                const Icon = item.icon;
                const active = idx === selectedIndex;
                return (
                  <li key={item.href}>
                    <button
                      type="button"
                      onMouseEnter={() => setSelectedIndex(idx)}
                      onClick={() => navigateTo(item.href)}
                      className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-left text-sm transition-colors cursor-pointer ${
                        active ? "bg-[#eef5f6] text-[#014251] font-semibold" : "text-[var(--foreground)] hover:bg-[#fafbfd]"
                      }`}
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon className={`h-4 w-4 ${active ? "text-[#014251]" : "text-[var(--text-dim)]"}`} aria-hidden />
                        <span>{item.label}</span>
                      </span>
                      <span className="flex items-center gap-2">
                        <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-dim)]">
                          {item.group}
                        </span>
                        <ArrowRight className={`h-3.5 w-3.5 ${active ? "text-[#014251]" : "text-transparent"}`} aria-hidden />
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-[var(--line)] bg-[#fafbfd] px-4 py-2 font-mono text-[10px] text-[var(--text-dim)]">
          <span>↑↓ Navigate · Enter Open · Esc Dismiss</span>
          <span>VeriSprint Cockpit</span>
        </div>
      </dialog>
    </>
  );
}
