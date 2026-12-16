"use client";

import Link from "next/link";

export default function GlobalError({ reset }: { error: Error; reset: () => void }) {
  return (
    <section className="mx-auto max-w-[760px] px-5 py-24 text-center sm:px-8">
      <p className="text-xs font-semibold uppercase tracking-wider text-[var(--vs-danger)]">Temporary error</p>
      <h1 className="mt-3 font-heading text-3xl font-bold tracking-tight text-[var(--vs-ink)]">
        We couldn&apos;t load this page.
      </h1>
      <p className="mt-4 text-base text-[var(--vs-text-secondary)]">
        Try again in a moment, or check the live service status page.
      </p>
      <div className="mt-8 flex flex-wrap justify-center gap-3">
        <button
          type="button"
          onClick={reset}
          className="inline-flex min-h-[44px] items-center rounded-[var(--vs-radius-control)] bg-[var(--vs-primary)] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[var(--vs-primary-hover)]"
        >
          Try again
        </button>
        <Link
          href="/status"
          className="inline-flex min-h-[44px] items-center rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-surface)] px-5 py-2.5 text-sm font-semibold text-[var(--vs-ink)]"
        >
          Service status
        </Link>
      </div>
    </section>
  );
}
