import Link from "next/link";
import Image from "next/image";
import { ArrowRight } from "lucide-react";
import { CONTACT_EMAIL, INSTALL_URL } from "@/lib/config";
import { CookiePreferencesButton } from "@/components/CookieConsent";

const COLUMNS: { index: string; title: string; links: { href: string; label: string }[] }[] = [
  {
    index: "01",
    title: "Product",
    links: [
      { href: "/platform", label: "Platform Overview" },
      { href: "/features", label: "All Features" },
      { href: "/how-it-works", label: "How It Works" },
      { href: "/pricing", label: "Pricing" },
      { href: "/demo", label: "Live Demo" },
      { href: "/security", label: "Security & Trust" },
    ],
  },
  {
    index: "02",
    title: "Capabilities",
    links: [
      { href: "/platform/verification-engine", label: "Verification Engine" },
      { href: "/platform/team-intelligence", label: "Team Intelligence" },
      { href: "/platform/risk-automation", label: "Risk & Automation" },
      { href: "/platform/reporting", label: "Reporting & Chat" },
      { href: "/platform/team-health", label: "Team Health" },
      { href: "/platform/enterprise", label: "Enterprise" },
    ],
  },
  {
    index: "03",
    title: "Resources",
    links: [
      { href: "/docs", label: "Help Center" },
      { href: "/changelog", label: "Changelog" },
      { href: "/status", label: "System Status" },
      { href: "/features/claimed-vs-shipped", label: "Claimed vs. Shipped" },
    ],
  },
  {
    index: "04",
    title: "Company",
    links: [
      { href: "/about", label: "About" },
      { href: "/contact", label: "Contact" },
    ],
  },
  {
    index: "05",
    title: "Legal",
    links: [
      { href: "/privacy", label: "Privacy Policy" },
      { href: "/terms", label: "Terms of Service" },
      { href: "/dpa", label: "Data Processing Agreement" },
    ],
  },
];

export function Footer() {
  return (
    <footer className="relative mt-8 overflow-hidden rounded-t-[36px] sm:rounded-t-[48px] bg-[#111318] text-[#9aa1b4]">
      <div className="mx-auto max-w-7xl px-6 pt-16 pb-12 sm:pt-20">
        {/* Top Split Studio Callout + Quick Actions */}
        <div className="grid gap-10 border-b border-white/10 pb-14 lg:grid-cols-12 lg:items-end">
          <div className="lg:col-span-6">
            <Link href="/" className="inline-flex items-center gap-3 text-xl font-bold text-white tracking-tight">
              <div className="flex h-9 w-9 items-center justify-center rounded-full bg-white shadow-xs">
                <Image src="/verisprint-color-logo.svg" alt="VeriSprint Logo" width={20} height={20} className="h-5 w-5" />
              </div>
              <span>VeriSprint</span>
            </Link>
            <p className="mt-5 max-w-md text-xl sm:text-2xl font-medium tracking-tight text-white/95 leading-snug">
              Evidence-backed engineering intelligence — grounded directly in git commits and diffs.
            </p>
            <div className="mt-6 flex flex-wrap items-center gap-3">
              <Link
                href="/status"
                className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.04] px-3.5 py-1.5 font-mono text-[11px] text-[#cfd5e4] transition-all hover:border-white/30 hover:bg-white/[0.08] hover:text-white"
              >
                <span className="relative flex h-2 w-2">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
                  <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
                </span>
                <span>System Status &amp; Health</span>
              </Link>
              <span className="font-mono text-[11px] text-[#757c90]">Read-only GitHub App by default</span>
            </div>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row lg:col-span-6 lg:justify-end">
            <Link
              href={INSTALL_URL}
              className="group inline-flex items-center justify-center gap-2 rounded-full bg-white px-7 py-3.5 text-sm font-bold text-[#111318] shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-[#7ce0eb]"
            >
              <span>Connect a GitHub repo</span>
              <span className="kinetic-arrow-wrap h-4 w-4" aria-hidden="true">
                <ArrowRight className="kinetic-arrow-primary h-4 w-4" strokeWidth={2.2} />
                <ArrowRight className="kinetic-arrow-clone h-4 w-4" strokeWidth={2.2} />
              </span>
            </Link>
            <Link
              href="/demo"
              className="inline-flex items-center justify-center rounded-full border border-white/20 bg-white/[0.04] px-7 py-3.5 text-sm font-semibold text-white transition-all duration-200 hover:-translate-y-0.5 hover:border-white/35 hover:bg-white/[0.09]"
            >
              Book a walkthrough
            </Link>
          </div>
        </div>

        {/* Navigation Grid with Editorial Index Labels */}
        <div className="grid grid-cols-2 gap-10 py-14 sm:grid-cols-3 lg:grid-cols-5">
          {COLUMNS.map((col) => (
            <div key={col.title}>
              <p className="font-mono text-[11px] font-semibold uppercase tracking-widest text-[#687085]">
                <span className="text-[#5ed0dc] mr-1.5">{col.index}</span>
                {col.title}
              </p>
              <ul className="mt-4 space-y-3 text-sm">
                {col.links.map((link) => (
                  <li key={link.href}>
                    <Link
                      href={link.href}
                      className="inline-block text-[#b8bfd0] transition-all duration-200 hover:translate-x-1 hover:text-white"
                    >
                      {link.label}
                    </Link>
                  </li>
                ))}
                {col.title === "Legal" && (
                  <li>
                    <CookiePreferencesButton className="inline-block text-[#b8bfd0] transition-all duration-200 hover:translate-x-1 hover:text-white cursor-pointer" />
                  </li>
                )}
              </ul>
            </div>
          ))}
        </div>

        {/* Bottom Architectural Brand Wordmark & Legal Row */}
        <div className="border-t border-white/10 pt-8">
          <div className="flex flex-col items-start justify-between gap-4 text-xs font-mono text-[#7c8398] sm:flex-row sm:items-center">
            <p>© {new Date().getFullYear()} VeriSprint. All rights reserved.</p>
            <div className="flex flex-wrap items-center gap-6">
              <Link href="/privacy" className="transition-colors hover:text-white">
                Privacy
              </Link>
              <Link href="/terms" className="transition-colors hover:text-white">
                Terms
              </Link>
              <Link href="/dpa" className="transition-colors hover:text-white">
                DPA
              </Link>
              <CookiePreferencesButton />
              <a href={`mailto:${CONTACT_EMAIL}`} className="text-[#b8bfd0] transition-colors hover:text-[#7ce0eb]">
                {CONTACT_EMAIL}
              </a>
            </div>
          </div>

          <div className="mt-10 select-none overflow-hidden text-center" aria-hidden="true">
            <span className="block font-sans text-[clamp(3.25rem,11vw,8.5rem)] font-bold tracking-[-0.06em] leading-[0.85] text-white/[0.045]">
              VERISPRINT
            </span>
          </div>
        </div>
      </div>
    </footer>
  );
}
