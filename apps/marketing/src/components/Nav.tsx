"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronDown, Menu, X } from "lucide-react";
import { LOGIN_URL } from "@/lib/config";
import { PRODUCTS } from "@/lib/products";

const RESOURCE_LINKS = [
  { href: "/how-it-works", label: "How it works", desc: "The pipeline from a git push to a verified score" },
  { href: "/security", label: "Security & Trust", desc: "Scopes, isolation, and what we don't claim" },
  { href: "/docs", label: "Help Center", desc: "Getting started and a guide for your role" },
  { href: "/changelog", label: "Changelog", desc: "What's shipped, release by release" },
  { href: "/status", label: "System status", desc: "Live checks, not a static claim" },
  { href: "/contact", label: "Contact", desc: "Talk to the team directly" },
];

/** Shared open/close behavior for both nav dropdowns — reachable by mouse
 * (hover) AND keyboard (focus), closes on Escape or when focus/hover leaves
 * the whole group. Links inside get `tabIndex={-1}` while closed so Tab
 * never stops on an invisible item. */
function useDropdown() {
  const [open, setOpen] = useState(false);
  return {
    open,
    containerProps: {
      onMouseEnter: () => setOpen(true),
      onMouseLeave: () => setOpen(false),
      onFocus: () => setOpen(true),
      onBlur: (e: React.FocusEvent) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) setOpen(false);
      },
      onKeyDown: (e: React.KeyboardEvent) => {
        if (e.key === "Escape") setOpen(false);
      },
    },
    close: () => setOpen(false),
  };
}

/** `/platform` is still a real, directly-linkable page (the "Platform
 * overview" row here, and what the trigger itself points to) — the six
 * rows below it are each their own page (/platform/[slug], see
 * src/lib/products.ts). */
function PlatformDropdown() {
  const { open, containerProps, close } = useDropdown();

  return (
    <div className="relative" {...containerProps}>
      <Link
        href="/platform"
        aria-haspopup="true"
        aria-expanded={open}
        className="flex items-center gap-1 hover:text-[var(--foreground)] transition-colors"
      >
        Platform
        <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} strokeWidth={2.5} />
      </Link>
      <div
        className={`absolute left-1/2 top-full z-50 w-72 -translate-x-1/2 pt-3 transition-all duration-150 ${
          open ? "visible opacity-100" : "invisible opacity-0"
        }`}
      >
        <div className="overflow-hidden rounded-xl border border-[var(--line)] bg-[var(--surface)] shadow-lg">
          <Link
            href="/platform"
            tabIndex={open ? 0 : -1}
            onClick={close}
            className="block border-b border-[var(--line)] px-4 py-3 text-sm font-bold text-[var(--foreground)] hover:bg-[var(--background)] transition-colors"
          >
            Platform overview
            <span className="block text-xs font-normal text-[var(--text-dim)]">All six products, one evidence source</span>
          </Link>
          {PRODUCTS.map((product) => (
            <Link
              key={product.slug}
              href={`/platform/${product.slug}`}
              tabIndex={open ? 0 : -1}
              onClick={close}
              className="block px-4 py-2.5 text-sm font-semibold text-[var(--text-muted)] hover:bg-[var(--background)] hover:text-[var(--foreground)] transition-colors"
            >
              {product.name}
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}

/** Groups the lower-intent pages (how it works, security, docs, changelog,
 * status, contact) behind one trigger instead of spreading them across the
 * top bar — same keyboard/ARIA pattern as PlatformDropdown. */
function ResourcesDropdown() {
  const { open, containerProps, close } = useDropdown();

  return (
    <div className="relative" {...containerProps}>
      <button
        type="button"
        aria-haspopup="true"
        aria-expanded={open}
        className="flex items-center gap-1 hover:text-[var(--foreground)] transition-colors"
      >
        Resources
        <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} strokeWidth={2.5} />
      </button>
      <div
        className={`absolute left-1/2 top-full z-50 w-72 -translate-x-1/2 pt-3 transition-all duration-150 ${
          open ? "visible opacity-100" : "invisible opacity-0"
        }`}
      >
        <div className="overflow-hidden rounded-xl border border-[var(--line)] bg-[var(--surface)] shadow-lg">
          {RESOURCE_LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              tabIndex={open ? 0 : -1}
              onClick={close}
              className="block px-4 py-2.5 text-sm font-semibold text-[var(--text-muted)] hover:bg-[var(--background)] hover:text-[var(--foreground)] transition-colors"
            >
              {link.label}
              <span className="block text-xs font-normal text-[var(--text-dim)]">{link.desc}</span>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}

const MOBILE_MENU_ID = "mobile-nav-menu";

export function Nav() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const menuToggleRef = useRef<HTMLButtonElement>(null);
  const wasOpenRef = useRef(false);

  // Safety net alongside each link's own onClick — covers back/forward
  // navigation and any other route change the explicit handlers miss.
  // Deferred to a microtask — direct setState in an effect body triggers
  // cascading renders (react-hooks/set-state-in-effect).
  useEffect(() => {
    queueMicrotask(() => setOpen(false));
  }, [pathname]);

  // Returns focus to the toggle button when the menu closes (but not on
  // first mount, when it was never open) — keyboard/screen-reader users
  // who opened it shouldn't lose their place on the page when it closes.
  useEffect(() => {
    if (!open && wasOpenRef.current) {
      menuToggleRef.current?.focus();
    }
    wasOpenRef.current = open;
  }, [open]);

  return (
    <header className="sticky top-0 z-50 glass-nav">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
        <Link href="/" className="flex items-center gap-2 text-xl font-bold text-[var(--foreground)] tracking-tight" onClick={() => setOpen(false)}>
          <img src="/verisprint-color-logo.svg" alt="VeriSprint Logo" className="h-8 w-8" />
          VeriSprint
        </Link>
        <nav aria-label="Primary" className="hidden items-center gap-8 text-sm font-semibold text-[var(--text-muted)] md:flex">
          <PlatformDropdown />
          <Link href="/pricing" className="hover:text-[var(--foreground)] transition-colors">
            Pricing
          </Link>
          <ResourcesDropdown />
        </nav>
        <div className="flex items-center gap-3">
          <a href={LOGIN_URL} className="hidden text-sm font-semibold text-[var(--text-muted)] hover:text-[var(--foreground)] transition-colors md:block">
            Sign in
          </a>
          <Link
            href="/demo"
            className="hidden rounded-full bg-brand px-6 py-2.5 text-sm font-bold text-[#04201f] transition-all hover:opacity-90 hover:scale-105 shadow-sm sm:block"
          >
            Get a demo
          </Link>
          <button
            ref={menuToggleRef}
            onClick={() => setOpen((v) => !v)}
            aria-label={open ? "Close menu" : "Open menu"}
            aria-expanded={open}
            aria-controls={MOBILE_MENU_ID}
            className="rounded-lg p-2 text-[var(--text-muted)] hover:bg-[var(--surface)] md:hidden"
          >
            {open ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
          </button>
        </div>
      </div>

      {open && (
        <div id={MOBILE_MENU_ID} className="border-t border-[var(--line)] bg-[var(--background)] md:hidden">
          <nav aria-label="Mobile" className="mx-auto flex max-w-7xl flex-col gap-1 px-6 py-4 text-sm font-semibold text-[var(--text-muted)]">
            <p className="px-2 pt-2 pb-1 text-xs font-bold uppercase tracking-wider text-[var(--text-dim)]">Platform</p>
            <Link href="/platform" onClick={() => setOpen(false)} className="rounded-lg px-2 py-2 hover:bg-[var(--surface)] hover:text-[var(--foreground)]">
              Platform overview
            </Link>
            {PRODUCTS.map((product) => (
              <Link
                key={product.slug}
                href={`/platform/${product.slug}`}
                onClick={() => setOpen(false)}
                className="rounded-lg px-2 py-2 pl-5 hover:bg-[var(--surface)] hover:text-[var(--foreground)]"
              >
                {product.name}
              </Link>
            ))}

            <div className="my-2 border-t border-[var(--line)]" />

            <Link href="/pricing" onClick={() => setOpen(false)} className="rounded-lg px-2 py-2 hover:bg-[var(--surface)] hover:text-[var(--foreground)]">
              Pricing
            </Link>

            <div className="my-2 border-t border-[var(--line)]" />

            <p className="px-2 pt-2 pb-1 text-xs font-bold uppercase tracking-wider text-[var(--text-dim)]">Resources</p>
            {RESOURCE_LINKS.map((link) => (
              <Link key={link.href} href={link.href} onClick={() => setOpen(false)} className="rounded-lg px-2 py-2 hover:bg-[var(--surface)] hover:text-[var(--foreground)]">
                {link.label}
              </Link>
            ))}

            <div className="my-2 border-t border-[var(--line)]" />

            <a href={LOGIN_URL} className="rounded-lg px-2 py-2 hover:bg-[var(--surface)] hover:text-[var(--foreground)]">
              Sign in
            </a>
            <Link
              href="/demo"
              onClick={() => setOpen(false)}
              className="mt-2 rounded-full bg-brand px-6 py-2.5 text-center text-sm font-bold text-[#04201f] transition-all hover:opacity-90"
            >
              Get a demo
            </Link>
          </nav>
        </div>
      )}
    </header>
  );
}
