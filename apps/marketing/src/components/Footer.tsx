"use client";

import Link from "next/link";
import { Check } from "lucide-react";
import { FOOTER_COLUMNS } from "@/content/marketing/navigation";
import { CONTACT_EMAIL } from "@/lib/config";

export function Footer() {
  const year = new Date().getFullYear();

  function openCookiePreferences() {
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("verisprint:open-cookie-preferences"));
    }
  }

  return (
    <footer className="border-t border-[var(--vs-border)] bg-[var(--vs-dark)] text-[var(--vs-dark-ink)]">
      <div className="mx-auto max-w-[1240px] px-5 py-16 sm:px-8 lg:px-12">
        <div className="grid gap-12 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <Link href="/" className="inline-flex items-center gap-2.5 text-white">
              <span
                aria-hidden="true"
                className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--vs-primary)] text-white"
              >
                <Check className="h-4 w-4 stroke-[2.75]" />
              </span>
              <span className="font-heading text-lg font-bold tracking-tight">VeriSprint</span>
            </Link>
            <p className="mt-4 max-w-xs text-sm leading-relaxed text-[var(--vs-dark-muted)]">
              Don&apos;t just trust that it&apos;s built. Verify it. Independent software delivery assurance from
              requirements, code, and authorized checks.
            </p>
            <p className="mt-4 text-xs text-[var(--vs-dark-muted)]">
              Contact:{" "}
              <a href={`mailto:${CONTACT_EMAIL}`} className="text-[var(--vs-accent)] underline hover:text-white">
                {CONTACT_EMAIL}
              </a>
            </p>
          </div>

          <div className="grid grid-cols-2 gap-8 sm:grid-cols-4 lg:col-span-8">
            {FOOTER_COLUMNS.map((col) => (
              <div key={col.heading}>
                <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--vs-accent)]">
                  {col.heading}
                </h2>
                <ul className="mt-4 space-y-2.5">
                  {col.links.map((link) => (
                    <li key={link.href}>
                      <Link
                        href={link.href}
                        className="text-sm text-[var(--vs-dark-muted)] transition-colors hover:text-white"
                      >
                        {link.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-14 flex flex-col items-start justify-between gap-4 border-t border-[var(--dark-line)] pt-8 text-xs text-[var(--vs-dark-muted)] sm:flex-row sm:items-center">
          <p>&copy; {year} VeriSprint. Legal documents are in draft review until counsel approval.</p>
          <div className="flex flex-wrap items-center gap-5">
            <Link href="/status" className="hover:text-white">
              Service status
            </Link>
            <button
              type="button"
              onClick={openCookiePreferences}
              className="underline hover:text-white"
            >
              Cookie preferences
            </button>
          </div>
        </div>
      </div>
    </footer>
  );
}
