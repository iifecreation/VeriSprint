"use client";

import { useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  BarChart3,
  BookOpen,
  ChevronDown,
  FileClock,
  HeartHandshake,
  KeyRound,
  Layers,
  Lock,
  Mail,
  Menu,
  MessagesSquare,
  Radar,
  ShieldCheck,
  Sparkles,
  Workflow,
  X,
} from "lucide-react";
import { LOGIN_URL } from "@/lib/config";
import { PRODUCTS } from "@/lib/products";

const PRODUCT_ICONS = [ShieldCheck, BarChart3, Radar, MessagesSquare, HeartHandshake, KeyRound];

const RESOURCE_LINKS = [
  { href: "/how-it-works", label: "How it works", desc: "Git push to verified score pipeline", icon: Workflow },
  { href: "/security", label: "Security & Trust", desc: "Scopes, isolation & candid posture", icon: Lock },
  { href: "/docs", label: "Help Center", desc: "Setup guides for every role", icon: BookOpen },
  { href: "/changelog", label: "Changelog", desc: "What shipped, release by release", icon: FileClock },
  { href: "/status", label: "System status", desc: "Live API, DB & worker checks", icon: Activity },
  { href: "/contact", label: "Contact", desc: "Talk to the engineering team", icon: Mail },
];

type NavKey = "platform" | "features" | "how-it-works" | "pricing" | "resources";

function useHoverFocusMenu() {
  const [open, setOpen] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const openMenu = () => {
    if (timerRef.current) clearTimeout(timerRef.current);
    setOpen(true);
  };

  const scheduleClose = () => {
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => setOpen(false), 120);
  };

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  return {
    open,
    openMenu,
    closeNow: () => {
      if (timerRef.current) clearTimeout(timerRef.current);
      setOpen(false);
    },
    containerProps: {
      onMouseEnter: openMenu,
      onMouseLeave: scheduleClose,
      onFocus: openMenu,
      onBlur: (e: React.FocusEvent) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) setOpen(false);
      },
      onKeyDown: (e: React.KeyboardEvent) => {
        if (e.key === "Escape") setOpen(false);
      },
    },
  };
}

export function Nav() {
  const pathname = usePathname() ?? "/";
  const prefersReduced = useReducedMotion();
  const mobileMenuId = useId();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [hoveredNav, setHoveredNav] = useState<NavKey | null>(null);

  const menuToggleRef = useRef<HTMLButtonElement>(null);
  const wasMobileOpenRef = useRef(false);

  const platformMenu = useHoverFocusMenu();
  const resourcesMenu = useHoverFocusMenu();

  useEffect(() => {
    const onScroll = () => {
      setScrolled(window.scrollY > 24);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      setMobileOpen(false);
      platformMenu.closeNow();
      resourcesMenu.closeNow();
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname]);

  useEffect(() => {
    if (!mobileOpen && wasMobileOpenRef.current) {
      menuToggleRef.current?.focus();
    }
    wasMobileOpenRef.current = mobileOpen;
  }, [mobileOpen]);

  const isPlatformActive = pathname.startsWith("/platform");
  const isFeaturesActive = pathname.startsWith("/features");
  const isHowItWorksActive = pathname === "/how-it-works";
  const isPricingActive = pathname === "/pricing";
  const isResourcesActive = RESOURCE_LINKS.some((l) => l.href !== "/how-it-works" && pathname.startsWith(l.href));

  const dropdownTransition = prefersReduced
    ? { duration: 0.01 }
    : { type: "spring" as const, stiffness: 380, damping: 30, mass: 0.8 };

  return (
    <header className="sticky top-0 z-50 transition-all duration-300">
      {/* Scroll progress indicator (CSS Scroll-Driven Animation inside @supports in globals.css) */}
      <div className="pointer-events-none fixed inset-x-0 top-0 z-[60] h-[2px] bg-transparent">
        <div className="scroll-progress-bar h-full w-full bg-gradient-to-r from-[#4fb8c4] via-[#7ef0fa] to-[#34d399]" />
      </div>

      <div
        className={`mx-auto transition-all duration-300 ease-out ${
          scrolled ? "max-w-5xl px-3 pt-3 sm:px-4" : "max-w-full px-0 pt-0"
        }`}
      >
        <div
          className={`mx-auto flex items-center justify-between transition-all duration-300 ease-out ${
            scrolled
              ? "rounded-full border border-white/15 bg-[#081114]/90 px-4 py-2 shadow-[0_20px_50px_-12px_rgba(0,0,0,0.85),inset_0_1px_0_rgba(255,255,255,0.09),0_0_0_1px_rgba(79,184,196,0.16)] backdrop-blur-2xl sm:px-6"
              : "max-w-7xl border-b border-[var(--line)] bg-[#060b0d]/75 px-6 py-3.5 backdrop-blur-lg"
          }`}
        >
          {/* Brand Logo */}
          <Link
            href="/"
            className="group flex items-center gap-2.5 text-lg font-bold tracking-tight text-[var(--foreground)]"
            onClick={() => setMobileOpen(false)}
          >
            <div className="relative flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--accent-neon)]/15 ring-1 ring-[var(--accent-neon)]/30 transition-transform duration-200 group-hover:scale-105">
              <img src="/verisprint-color-logo.svg" alt="VeriSprint Logo" className="h-5 w-5" />
            </div>
            <span>VeriSprint</span>
          </Link>

          {/* Desktop Navigation with morphing hover pill & mega menus */}
          <nav
            aria-label="Primary"
            onMouseLeave={() => setHoveredNav(null)}
            className="hidden items-center gap-1 text-sm font-medium text-[var(--text-muted)] md:flex"
          >
            {/* Platform Mega Menu */}
            <div
              className="relative"
              {...platformMenu.containerProps}
              onMouseEnter={() => {
                setHoveredNav("platform");
                platformMenu.openMenu();
              }}
            >
              <Link
                href="/platform"
                aria-current={isPlatformActive ? "page" : undefined}
                aria-expanded={platformMenu.open}
                className={`relative flex items-center gap-1.5 rounded-lg px-3.5 py-2 transition-colors ${
                  isPlatformActive ? "font-semibold text-[var(--foreground)]" : "hover:text-[var(--foreground)]"
                }`}
              >
                {hoveredNav === "platform" && !prefersReduced && (
                  <motion.span
                    layoutId="nav-hover-pill"
                    className="absolute inset-0 -z-10 rounded-lg bg-white/[0.08] ring-1 ring-white/10"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                  />
                )}
                <span>Platform</span>
                <ChevronDown
                  className={`h-3.5 w-3.5 transition-transform duration-200 ${platformMenu.open ? "rotate-180 text-[var(--accent-text-safe)]" : ""}`}
                  strokeWidth={2.3}
                />
                {isPlatformActive && (
                  <span className="absolute inset-x-3.5 -bottom-[1px] h-[2px] rounded-full bg-[var(--accent-neon)] shadow-[0_0_8px_#4fb8c4]" />
                )}
              </Link>

              <AnimatePresence>
                {platformMenu.open && (
                  <motion.div
                    initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: 10, scale: 0.97 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={prefersReduced ? { opacity: 0 } : { opacity: 0, y: 8, scale: 0.98 }}
                    transition={dropdownTransition}
                    className="absolute left-1/2 top-full z-50 w-[640px] -translate-x-1/2 pt-3"
                  >
                    <div className="overflow-hidden rounded-2xl border border-white/15 bg-[#0a1316]/95 p-3 shadow-[0_24px_64px_-12px_rgba(0,0,0,0.85),0_0_0_1px_rgba(79,184,196,0.16)] backdrop-blur-2xl">
                      <div className="grid grid-cols-12 gap-3">
                        <div className="col-span-8 grid grid-cols-2 gap-1.5">
                          {PRODUCTS.map((product, idx) => {
                            const Icon = PRODUCT_ICONS[idx % PRODUCT_ICONS.length];
                            const activeItem = pathname === `/platform/${product.slug}`;
                            return (
                              <Link
                                key={product.slug}
                                href={`/platform/${product.slug}`}
                                onClick={platformMenu.closeNow}
                                className={`group flex items-start gap-3 rounded-xl p-2.5 transition-all ${
                                  activeItem
                                    ? "bg-[var(--accent-neon)]/15 ring-1 ring-[var(--accent-neon)]/35"
                                    : "hover:bg-white/[0.06]"
                                }`}
                              >
                                <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-neon)]/12 text-[var(--accent-text-safe)] ring-1 ring-[var(--accent-neon)]/25 transition-colors group-hover:bg-[var(--accent-neon)]/20">
                                  <Icon className="h-4 w-4" strokeWidth={2} />
                                </div>
                                <div className="min-w-0">
                                  <p className="text-xs font-semibold text-[var(--foreground)] group-hover:text-[var(--accent-text-safe)]">
                                    {product.name}
                                  </p>
                                  <p className="mt-0.5 line-clamp-2 text-[11px] leading-snug text-[var(--text-dim)]">
                                    {product.stat.label}
                                  </p>
                                </div>
                              </Link>
                            );
                          })}
                        </div>

                        <div className="col-span-4 flex flex-col justify-between rounded-xl border border-white/10 bg-[linear-gradient(160deg,rgba(79,184,196,0.14)_0%,rgba(12,21,24,0.85)_100%)] p-4">
                          <div>
                            <div className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-neon)]/15 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--accent-text-safe)]">
                              <Sparkles className="h-3 w-3" /> Architecture
                            </div>
                            <p className="mt-3 text-sm font-bold text-[var(--foreground)]">Platform Overview</p>
                            <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-muted)]">
                              Six verification &amp; intelligence workflows powered by one commit-level Evidence Ledger.
                            </p>
                          </div>
                          <Link
                            href="/platform"
                            onClick={platformMenu.closeNow}
                            className="mt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--accent-text-safe)] hover:underline"
                          >
                            <span>Explore architecture</span>
                            <ArrowRight className="h-3.5 w-3.5" />
                          </Link>
                        </div>
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {/* Direct top-level links */}
            <Link
              href="/features"
              aria-current={isFeaturesActive ? "page" : undefined}
              onMouseEnter={() => setHoveredNav("features")}
              className={`relative rounded-lg px-3.5 py-2 transition-colors ${
                isFeaturesActive ? "font-semibold text-[var(--foreground)]" : "hover:text-[var(--foreground)]"
              }`}
            >
              {hoveredNav === "features" && !prefersReduced && (
                <motion.span
                  layoutId="nav-hover-pill"
                  className="absolute inset-0 -z-10 rounded-lg bg-white/[0.08] ring-1 ring-white/10"
                  transition={{ type: "spring", stiffness: 420, damping: 32 }}
                />
              )}
              <span>Features</span>
              {isFeaturesActive && (
                <span className="absolute inset-x-3.5 -bottom-[1px] h-[2px] rounded-full bg-[var(--accent-neon)] shadow-[0_0_8px_#4fb8c4]" />
              )}
            </Link>

            <Link
              href="/how-it-works"
              aria-current={isHowItWorksActive ? "page" : undefined}
              onMouseEnter={() => setHoveredNav("how-it-works")}
              className={`relative rounded-lg px-3.5 py-2 transition-colors ${
                isHowItWorksActive ? "font-semibold text-[var(--foreground)]" : "hover:text-[var(--foreground)]"
              }`}
            >
              {hoveredNav === "how-it-works" && !prefersReduced && (
                <motion.span
                  layoutId="nav-hover-pill"
                  className="absolute inset-0 -z-10 rounded-lg bg-white/[0.08] ring-1 ring-white/10"
                  transition={{ type: "spring", stiffness: 420, damping: 32 }}
                />
              )}
              <span>How it works</span>
              {isHowItWorksActive && (
                <span className="absolute inset-x-3.5 -bottom-[1px] h-[2px] rounded-full bg-[var(--accent-neon)] shadow-[0_0_8px_#4fb8c4]" />
              )}
            </Link>

            <Link
              href="/pricing"
              aria-current={isPricingActive ? "page" : undefined}
              onMouseEnter={() => setHoveredNav("pricing")}
              className={`relative rounded-lg px-3.5 py-2 transition-colors ${
                isPricingActive ? "font-semibold text-[var(--foreground)]" : "hover:text-[var(--foreground)]"
              }`}
            >
              {hoveredNav === "pricing" && !prefersReduced && (
                <motion.span
                  layoutId="nav-hover-pill"
                  className="absolute inset-0 -z-10 rounded-lg bg-white/[0.08] ring-1 ring-white/10"
                  transition={{ type: "spring", stiffness: 420, damping: 32 }}
                />
              )}
              <span>Pricing</span>
              {isPricingActive && (
                <span className="absolute inset-x-3.5 -bottom-[1px] h-[2px] rounded-full bg-[var(--accent-neon)] shadow-[0_0_8px_#4fb8c4]" />
              )}
            </Link>

            {/* Resources Dropdown */}
            <div
              className="relative"
              {...resourcesMenu.containerProps}
              onMouseEnter={() => {
                setHoveredNav("resources");
                resourcesMenu.openMenu();
              }}
            >
              <button
                type="button"
                aria-expanded={resourcesMenu.open}
                className={`relative flex items-center gap-1.5 rounded-lg px-3.5 py-2 transition-colors ${
                  isResourcesActive ? "font-semibold text-[var(--foreground)]" : "hover:text-[var(--foreground)]"
                }`}
              >
                {hoveredNav === "resources" && !prefersReduced && (
                  <motion.span
                    layoutId="nav-hover-pill"
                    className="absolute inset-0 -z-10 rounded-lg bg-white/[0.08] ring-1 ring-white/10"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                  />
                )}
                <span>Resources</span>
                <ChevronDown
                  className={`h-3.5 w-3.5 transition-transform duration-200 ${resourcesMenu.open ? "rotate-180 text-[var(--accent-text-safe)]" : ""}`}
                  strokeWidth={2.3}
                />
                {isResourcesActive && (
                  <span className="absolute inset-x-3.5 -bottom-[1px] h-[2px] rounded-full bg-[var(--accent-neon)] shadow-[0_0_8px_#4fb8c4]" />
                )}
              </button>

              <AnimatePresence>
                {resourcesMenu.open && (
                  <motion.div
                    initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: 10, scale: 0.97 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={prefersReduced ? { opacity: 0 } : { opacity: 0, y: 8, scale: 0.98 }}
                    transition={dropdownTransition}
                    className="absolute right-0 top-full z-50 w-[440px] pt-3"
                  >
                    <div className="overflow-hidden rounded-2xl border border-white/15 bg-[#0a1316]/95 p-3 shadow-[0_24px_64px_-12px_rgba(0,0,0,0.85),0_0_0_1px_rgba(79,184,196,0.16)] backdrop-blur-2xl">
                      <div className="grid grid-cols-2 gap-1.5">
                        {RESOURCE_LINKS.map((link) => {
                          const Icon = link.icon;
                          const active = pathname === link.href;
                          return (
                            <Link
                              key={link.href}
                              href={link.href}
                              onClick={resourcesMenu.closeNow}
                              className={`group flex items-start gap-2.5 rounded-xl p-2.5 transition-all ${
                                active
                                  ? "bg-[var(--accent-neon)]/15 ring-1 ring-[var(--accent-neon)]/35"
                                  : "hover:bg-white/[0.06]"
                              }`}
                            >
                              <Icon
                                className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent-text-safe)]"
                                strokeWidth={2}
                              />
                              <div>
                                <span className="block text-xs font-semibold text-[var(--foreground)] group-hover:text-[var(--accent-text-safe)]">
                                  {link.label}
                                </span>
                                <span className="mt-0.5 block text-[11px] leading-snug text-[var(--text-dim)]">
                                  {link.desc}
                                </span>
                              </div>
                            </Link>
                          );
                        })}
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </nav>

          {/* Right CTA Cluster */}
          <div className="flex items-center gap-2.5">
            <a
              href={LOGIN_URL}
              className="hidden rounded-lg px-3.5 py-2 text-sm font-medium text-[var(--text-muted)] transition-colors hover:bg-white/[0.06] hover:text-[var(--foreground)] md:block"
            >
              Sign in
            </a>
            <Link
              href="/demo"
              className="group hidden items-center gap-1.5 rounded-full bg-gradient-to-br from-[#6ad0db] to-[#2f8b95] px-5 py-2 text-sm font-bold text-[#04201f] shadow-[0_0_26px_rgba(79,184,196,0.34),inset_0_1px_0_rgba(255,255,255,0.45)] transition-all duration-200 hover:-translate-y-0.5 hover:shadow-[0_0_36px_rgba(79,184,196,0.5)] sm:inline-flex"
            >
              <span>Get a demo</span>
              <span className="kinetic-arrow-wrap h-3.5 w-3.5" aria-hidden="true">
                <ArrowRight className="kinetic-arrow-primary h-3.5 w-3.5" strokeWidth={2.3} />
                <ArrowRight className="kinetic-arrow-clone h-3.5 w-3.5" strokeWidth={2.3} />
              </span>
            </Link>
            <button
              ref={menuToggleRef}
              type="button"
              onClick={() => setMobileOpen((v) => !v)}
              aria-label={mobileOpen ? "Close menu" : "Open menu"}
              aria-expanded={mobileOpen}
              aria-controls={mobileMenuId}
              className="rounded-xl border border-white/10 bg-white/[0.04] p-2 text-[var(--text-muted)] transition-colors hover:bg-white/[0.08] hover:text-[var(--foreground)] md:hidden"
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>
      </div>

      {/* Animated Mobile Navigation Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            id={mobileMenuId}
            initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: -12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={prefersReduced ? { opacity: 0 } : { opacity: 0, y: -12 }}
            transition={{ duration: 0.2 }}
            onKeyDown={(e) => {
              if (e.key === "Escape") setMobileOpen(false);
            }}
            className="mx-3 mt-2 max-h-[82dvh] overflow-y-auto rounded-2xl border border-white/15 bg-[#091215]/96 p-4 shadow-2xl backdrop-blur-2xl md:hidden"
          >
            <nav aria-label="Mobile" className="flex flex-col gap-1 text-sm font-medium text-[var(--text-muted)]">
              <p className="px-2 pt-1 pb-1 font-mono text-[11px] font-bold uppercase tracking-wider text-[var(--text-dim)]">
                Platform
              </p>
              <Link
                href="/platform"
                aria-current={pathname === "/platform" ? "page" : undefined}
                onClick={() => setMobileOpen(false)}
                className="flex items-center gap-2 rounded-lg px-2.5 py-2 hover:bg-white/[0.06] hover:text-[var(--foreground)]"
              >
                <Layers className="h-4 w-4 text-[var(--accent-text-safe)]" />
                Platform overview
              </Link>
              {PRODUCTS.map((product) => (
                <Link
                  key={product.slug}
                  href={`/platform/${product.slug}`}
                  aria-current={pathname === `/platform/${product.slug}` ? "page" : undefined}
                  onClick={() => setMobileOpen(false)}
                  className="rounded-lg px-2.5 py-2 pl-8 hover:bg-white/[0.06] hover:text-[var(--foreground)]"
                >
                  {product.name}
                </Link>
              ))}

              <div className="my-2 border-t border-[var(--line)]" />

              <Link href="/features" onClick={() => setMobileOpen(false)} className="rounded-lg px-2.5 py-2 hover:bg-white/[0.06] hover:text-[var(--foreground)]">
                Features
              </Link>
              <Link href="/pricing" onClick={() => setMobileOpen(false)} className="rounded-lg px-2.5 py-2 hover:bg-white/[0.06] hover:text-[var(--foreground)]">
                Pricing
              </Link>

              <div className="my-2 border-t border-[var(--line)]" />

              <p className="px-2 pt-1 pb-1 font-mono text-[11px] font-bold uppercase tracking-wider text-[var(--text-dim)]">
                Resources
              </p>
              {RESOURCE_LINKS.map((link) => (
                <Link
                  key={link.href}
                  href={link.href}
                  aria-current={pathname === link.href ? "page" : undefined}
                  onClick={() => setMobileOpen(false)}
                  className="rounded-lg px-2.5 py-2 hover:bg-white/[0.06] hover:text-[var(--foreground)]"
                >
                  {link.label}
                </Link>
              ))}

              <div className="my-2 border-t border-[var(--line)]" />

              <a href={LOGIN_URL} className="rounded-lg px-2.5 py-2 hover:bg-white/[0.06] hover:text-[var(--foreground)]">
                Sign in
              </a>
              <Link
                href="/demo"
                onClick={() => setMobileOpen(false)}
                className="mt-2 rounded-full bg-brand px-6 py-2.5 text-center text-sm font-bold text-[#04201f] transition-all hover:opacity-90"
              >
                Get a demo
              </Link>
            </nav>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
