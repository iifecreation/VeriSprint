import Link from "next/link";

export default function NotFound() {
  return (
    <section className="mx-auto max-w-[760px] px-5 py-24 text-center sm:px-8">
      <p className="text-xs font-semibold uppercase tracking-wider text-[var(--vs-primary)]">404 — Page not found</p>
      <h1 className="mt-3 font-heading text-4xl font-bold tracking-tight text-[var(--vs-ink)]">
        That route does not exist.
      </h1>
      <p className="mt-4 text-base leading-relaxed text-[var(--vs-text-secondary)]">
        Check the URL or explore VeriSprint&apos;s published overview, documentation, and example report.
      </p>
      <div className="mt-8 flex flex-wrap justify-center gap-3">
        <Link
          href="/"
          className="inline-flex min-h-[44px] items-center rounded-[var(--vs-radius-control)] bg-[var(--vs-primary)] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[var(--vs-primary-hover)]"
        >
          Back to home
        </Link>
        <Link
          href="/product"
          className="inline-flex min-h-[44px] items-center rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-surface)] px-5 py-2.5 text-sm font-semibold text-[var(--vs-ink)] hover:bg-[var(--background-alt)]"
        >
          Platform overview
        </Link>
      </div>
    </section>
  );
}
