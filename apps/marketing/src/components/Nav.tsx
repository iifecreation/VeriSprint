"use client";

import { useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowRight, Check, ChevronDown, Menu, X } from "lucide-react";
import { NAV_GROUPS } from "@/content/marketing/navigation";
import { LOGIN_URL } from "@/lib/config";

export function Nav() {
  const pathname = usePathname() ?? "/";
  const [openState, setOpenState] = useState<{ group: string | null; path: string }>({ group: null, path: pathname });
  const [mobileState, setMobileState] = useState<{ open: boolean; path: string }>({ open: false, path: pathname });
  const [mobileExpanded, setMobileExpanded] = useState<string | null>("product");
  const navRef = useRef<HTMLElement>(null);
  const triggerRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const mobileBtnRef = useRef<HTMLButtonElement>(null);
  const mobilePanelId = useId();

  const openGroup = openState.path === pathname ? openState.group : null;
  const mobileOpen = mobileState.path === pathname ? mobileState.open : false;
  const setOpenGroup = (group: string | null) => setOpenState({ group, path: pathname });
  const setMobileOpen = (open: boolean) => setMobileState({ open, path: pathname });

  // Close on Escape and outside click, restoring focus to trigger
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        if (openGroup) {
          const prev = openGroup;
          setOpenState({ group: null, path: pathname });
          triggerRefs.current[prev]?.focus();
        } else if (mobileOpen) {
          setMobileState({ open: false, path: pathname });
          mobileBtnRef.current?.focus();
        }
      }
    }
    function onPointerDown(e: MouseEvent) {
      if (openGroup && navRef.current && !navRef.current.contains(e.target as Node)) {
        setOpenState({ group: null, path: pathname });
      }
    }
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, [openGroup, mobileOpen, pathname]);

  // Lock body scroll when mobile sheet is open
  useEffect(() => {
    if (!mobileOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [mobileOpen]);

  const activeGroup = NAV_GROUPS.find((g) => g.id === openGroup) ?? null;

  return (
    <header
      ref={navRef}
      className="sticky top-0 z-50 border-b border-[var(--vs-border)] bg-[var(--vs-canvas)]/95 backdrop-blur-md"
    >
      <div className="mx-auto flex h-16 max-w-[1240px] items-center justify-between gap-4 px-5 sm:px-8 lg:h-[72px] lg:px-12">
        {/* Wordmark + Check motif */}
        <Link
          href="/"
          className="inline-flex items-center gap-2.5 rounded-lg text-[var(--vs-ink)] focus-visible:outline-2 focus-visible:outline-[var(--vs-focus)]"
          aria-label="VeriSprint home"
        >
          <span
            aria-hidden="true"
            className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--vs-primary)] text-white"
          >
            <Check className="h-4 w-4 stroke-[2.75]" />
          </span>
          <span className="font-heading text-lg font-bold tracking-tight">VeriSprint</span>
        </Link>

        {/* Desktop primary navigation — disclosure buttons (no role="menu" for site links) */}
        <nav aria-label="Primary" className="hidden items-center gap-1 lg:flex">
          {NAV_GROUPS.map((group) => {
            const isOpen = openGroup === group.id;
            const isActive = group.items.some((i) => pathname === i.href || (i.href !== "/" && pathname.startsWith(i.href + "/")));
            return (
              <button
                key={group.id}
                ref={(el) => {
                  triggerRefs.current[group.id] = el;
                }}
                type="button"
                aria-expanded={isOpen}
                aria-controls={`nav-panel-${group.id}`}
                onClick={() => setOpenGroup(isOpen ? null : group.id)}
                className={`inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--vs-radius-control)] px-3.5 py-2 text-sm font-medium transition-colors duration-[var(--vs-duration-fast)] ${
                  isOpen || isActive
                    ? "bg-[var(--vs-surface)] text-[var(--vs-ink)]"
                    : "text-[var(--vs-text-secondary)] hover:bg-[var(--vs-surface)]/70 hover:text-[var(--vs-ink)]"
                }`}
              >
                <span>{group.label}</span>
                <ChevronDown
                  aria-hidden="true"
                  className={`h-4 w-4 transition-transform duration-[var(--vs-duration-fast)] ${isOpen ? "rotate-180" : ""}`}
                />
              </button>
            );
          })}
          <Link
            href="/pricing"
            aria-current={pathname === "/pricing" ? "page" : undefined}
            className={`inline-flex min-h-[44px] items-center rounded-[var(--vs-radius-control)] px-3.5 py-2 text-sm font-medium transition-colors duration-[var(--vs-duration-fast)] ${
              pathname === "/pricing"
                ? "bg-[var(--vs-surface)] text-[var(--vs-ink)]"
                : "text-[var(--vs-text-secondary)] hover:bg-[var(--vs-surface)]/70 hover:text-[var(--vs-ink)]"
            }`}
          >
            Pricing
          </Link>
        </nav>

        {/* Right actions */}
        <div className="hidden items-center gap-3 lg:flex">
          <a
            href={LOGIN_URL}
            className="inline-flex min-h-[44px] items-center rounded-[var(--vs-radius-control)] px-3.5 py-2 text-sm font-medium text-[var(--vs-ink)] transition-colors hover:bg-[var(--vs-surface)]"
          >
            Sign in
          </a>
          <Link
            href="/demo"
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--vs-radius-control)] bg-[var(--vs-primary)] px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-[var(--vs-primary-hover)]"
          >
            <span>Request demo</span>
            <ArrowRight aria-hidden="true" className="h-4 w-4" />
          </Link>
        </div>

        {/* Mobile menu trigger */}
        <button
          ref={mobileBtnRef}
          type="button"
          aria-expanded={mobileOpen}
          aria-controls={mobilePanelId}
          aria-label={mobileOpen ? "Close menu" : "Open menu"}
          onClick={() => setMobileOpen(!mobileOpen)}
          className="inline-flex h-11 w-11 items-center justify-center rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-surface)] text-[var(--vs-ink)] lg:hidden"
        >
          {mobileOpen ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
        </button>
      </div>

      {/* Desktop mega-menu disclosure panel */}
      {activeGroup && (
        <div
          id={`nav-panel-${activeGroup.id}`}
          className="hidden border-t border-[var(--vs-border)] bg-[var(--vs-surface)] shadow-lg lg:block"
        >
          <div className="mx-auto grid max-w-[1240px] grid-cols-12 gap-8 px-12 py-8">
            <div className="col-span-8 grid grid-cols-2 gap-3">
              {activeGroup.items.map((item) => {
                const current = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={current ? "page" : undefined}
                    onClick={() => setOpenGroup(null)}
                    className={`rounded-xl border p-3.5 transition-colors ${
                      current
                        ? "border-[var(--vs-primary)]/40 bg-[var(--vs-canvas)]"
                        : "border-transparent hover:border-[var(--vs-border)] hover:bg-[var(--vs-canvas)]"
                    }`}
                  >
                    <p className="text-sm font-semibold text-[var(--vs-ink)]">{item.label}</p>
                    {item.description && (
                      <p className="mt-1 text-xs leading-relaxed text-[var(--vs-text-secondary)]">{item.description}</p>
                    )}
                  </Link>
                );
              })}
            </div>
            {activeGroup.featured && (
              <div className="col-span-4 flex flex-col justify-between rounded-2xl bg-[var(--vs-dark)] p-6 text-[var(--vs-dark-ink)]">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-[var(--vs-accent)]">
                    {activeGroup.featured.eyebrow}
                  </p>
                  <p className="mt-2 font-heading text-lg font-semibold text-white">{activeGroup.featured.title}</p>
                  <p className="mt-2 text-sm leading-relaxed text-[var(--vs-dark-muted)]">
                    {activeGroup.featured.description}
                  </p>
                </div>
                <Link
                  href={activeGroup.featured.href}
                  onClick={() => setOpenGroup(null)}
                  className="mt-5 inline-flex items-center gap-1.5 text-sm font-semibold text-[var(--vs-accent)] hover:underline"
                >
                  <span>{activeGroup.featured.cta}</span>
                  <ArrowRight aria-hidden="true" className="h-4 w-4" />
                </Link>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Mobile navigation sheet */}
      {mobileOpen && (
        <div
          id={mobilePanelId}
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation"
          className="fixed inset-x-0 top-16 bottom-0 z-50 overflow-y-auto border-t border-[var(--vs-border)] bg-[var(--vs-canvas)] px-5 py-6 lg:hidden"
        >
          <nav aria-label="Mobile" className="space-y-2">
            {NAV_GROUPS.map((group) => {
              const expanded = mobileExpanded === group.id;
              return (
                <div key={group.id} className="rounded-xl border border-[var(--vs-border)] bg-[var(--vs-surface)]">
                  <button
                    type="button"
                    aria-expanded={expanded}
                    onClick={() => setMobileExpanded(expanded ? null : group.id)}
                    className="flex min-h-[48px] w-full items-center justify-between px-4 py-3 text-left text-base font-semibold text-[var(--vs-ink)]"
                  >
                    <span>{group.label}</span>
                    <ChevronDown
                      aria-hidden="true"
                      className={`h-4 w-4 transition-transform ${expanded ? "rotate-180" : ""}`}
                    />
                  </button>
                  {expanded && (
                    <ul className="space-y-1 border-t border-[var(--vs-border)] px-3 py-2">
                      {group.items.map((item) => (
                        <li key={item.href}>
                          <Link
                            href={item.href}
                            aria-current={pathname === item.href ? "page" : undefined}
                            onClick={() => setMobileOpen(false)}
                            className="block rounded-lg px-3 py-2.5 text-sm font-medium text-[var(--vs-text-secondary)] hover:bg-[var(--vs-canvas)] hover:text-[var(--vs-ink)]"
                          >
                            {item.label}
                          </Link>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              );
            })}

            <Link
              href="/pricing"
              onClick={() => setMobileOpen(false)}
              className="flex min-h-[48px] items-center rounded-xl border border-[var(--vs-border)] bg-[var(--vs-surface)] px-4 text-base font-semibold text-[var(--vs-ink)]"
            >
              Pricing
            </Link>

            <div className="grid gap-3 pt-4">
              <Link
                href="/demo"
                onClick={() => setMobileOpen(false)}
                className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-[var(--vs-radius-control)] bg-[var(--vs-primary)] px-5 py-3 text-sm font-semibold text-white hover:bg-[var(--vs-primary-hover)]"
              >
                <span>Request demo</span>
                <ArrowRight aria-hidden="true" className="h-4 w-4" />
              </Link>
              <a
                href={LOGIN_URL}
                className="inline-flex min-h-[48px] items-center justify-center rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-surface)] px-5 py-3 text-sm font-semibold text-[var(--vs-ink)]"
              >
                Sign in
              </a>
            </div>
          </nav>
        </div>
      )}
    </header>
  );
}
