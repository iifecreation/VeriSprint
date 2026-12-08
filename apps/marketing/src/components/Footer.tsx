import Link from "next/link";
import Image from "next/image";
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
    <footer className="relative border-t border-[var(--line)] bg-white text-[var(--text-muted)]">
      <div className="mx-auto max-w-7xl px-6 py-16">
        <div className="grid grid-cols-2 gap-8 sm:grid-cols-4 lg:grid-cols-6">
          <div className="col-span-2 lg:col-span-2">
            <Link href="/" className="flex items-center gap-2.5 text-xl font-bold text-[#111111] tracking-tight">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#f2f4f8] ring-1 ring-[#e2e5ef]">
                <Image src="/verisprint-color-logo.svg" alt="VeriSprint Logo" width={20} height={20} className="h-5 w-5" />
              </div>
              VeriSprint
            </Link>
            <p className="mt-4 max-w-xs text-sm text-[var(--text-dim)] leading-relaxed">
              What actually shipped — backed by commits, deterministic Evidence Ledgers, and inspectable diffs.
            </p>
            <Link
              href="/status"
              className="mt-5 inline-flex items-center gap-2 rounded-full border border-[var(--line)] bg-[#fafafc] px-3.5 py-1.5 font-mono text-[11px] text-[var(--text-muted)] transition-all hover:border-[#014251]/35 hover:bg-[#f2f4f8] hover:text-[#111111]"
            >
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-500 opacity-60" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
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
                    <Link href={link.href} className="text-[var(--text-muted)] transition-colors hover:text-[#014251]">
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
          <a href={`mailto:${CONTACT_EMAIL}`} className="transition-colors hover:text-[#111111]">
            {CONTACT_EMAIL}
          </a>
        </div>
      </div>
    </footer>
  );
}
