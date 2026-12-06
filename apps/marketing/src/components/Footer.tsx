import Link from "next/link";
import { CONTACT_EMAIL } from "@/lib/config";

const COLUMNS: { title: string; links: { href: string; label: string }[] }[] = [
  {
    title: "Product",
    links: [
      { href: "/platform", label: "Platform" },
      { href: "/features", label: "Features" },
      { href: "/demo", label: "Demo" },
      { href: "/how-it-works", label: "How it works" },
      { href: "/pricing", label: "Pricing" },
      { href: "/security", label: "Security & Trust" },
      { href: "/status", label: "Status" },
    ],
  },
  {
    title: "Resources",
    links: [
      { href: "/docs", label: "Help Center" },
      { href: "/changelog", label: "Changelog" },
    ],
  },
  {
    title: "Company",
    links: [
      { href: "/about", label: "About" },
      { href: "/contact", label: "Contact" },
    ],
  },
  {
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
    <footer className="relative border-t border-[var(--line)] bg-[#05090b] text-[var(--text-muted)]">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[var(--accent-neon)]/40 to-transparent" aria-hidden />
      <div className="mx-auto max-w-7xl px-6 py-16">
        <div className="grid grid-cols-2 gap-8 sm:grid-cols-4 lg:grid-cols-6">
          <div className="col-span-2 lg:col-span-2">
            <Link href="/" className="flex items-center gap-2.5 text-xl font-bold text-[var(--foreground)] tracking-tight">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--accent-neon)]/15 ring-1 ring-[var(--accent-neon)]/30">
                <img src="/verisprint-color-logo.svg" alt="VeriSprint Logo" className="h-5 w-5" />
              </div>
              VeriSprint
            </Link>
            <p className="mt-4 max-w-xs text-sm text-[var(--text-dim)] leading-relaxed">
              What actually shipped — backed by commits, deterministic Evidence Ledgers, and inspectable diffs.
            </p>
            <Link
              href="/status"
              className="mt-5 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.03] px-3.5 py-1.5 font-mono text-[11px] text-[var(--text-muted)] shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] transition-all hover:border-[var(--accent-neon)]/40 hover:bg-white/[0.06] hover:text-[var(--foreground)]"
            >
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
              </span>
              <span>System Status &amp; Health</span>
            </Link>
          </div>
          {COLUMNS.map((col) => (
            <div key={col.title}>
              <h3 className="text-xs font-semibold uppercase tracking-wider font-mono text-[var(--text-dim)]">{col.title}</h3>
              <ul className="mt-4 space-y-3 text-sm">
                {col.links.map((link) => (
                  <li key={link.href}>
                    <Link href={link.href} className="text-[var(--text-muted)] transition-colors hover:text-[var(--accent-text-safe)]">
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <div className="mt-16 flex flex-col items-start justify-between gap-4 border-t border-[var(--line)] pt-8 text-sm text-[var(--text-dim)] sm:flex-row sm:items-center">
          <p>© {new Date().getFullYear()} VeriSprint. All rights reserved.</p>
          <a href={`mailto:${CONTACT_EMAIL}`} className="transition-colors hover:text-[var(--foreground)]">
            {CONTACT_EMAIL}
          </a>
        </div>
      </div>
    </footer>
  );
}
