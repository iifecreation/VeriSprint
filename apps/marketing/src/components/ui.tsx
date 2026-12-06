import type { ReactNode } from "react";
import Link from "next/link";

export function Section({
  children,
  className = "",
  variant = "default",
  innerClassName,
  background,
  id,
}: {
  children: ReactNode;
  className?: string;
  variant?: "default" | "sky" | "dark";
  innerClassName?: string;
  background?: ReactNode;
  id?: string;
}) {
  const bgClass =
    variant === "sky"
      ? "bg-sky-gradient"
      : variant === "dark"
      ? "bg-dark-section"
      : "bg-[var(--background)]";
  return (
    <section id={id} className={`relative overflow-hidden ${bgClass} ${className}`}>
      {background}
      <div className={`mx-auto max-w-7xl px-6 relative z-10 ${innerClassName ?? "py-20 sm:py-28"}`}>{children}</div>
    </section>
  );
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return (
    <p className="inline-flex items-center gap-2 rounded-full bg-[var(--accent-neon)]/12 px-4 py-1.5 text-xs font-mono font-semibold text-[var(--accent-text-safe)] ring-1 ring-[var(--accent-neon)]/30 ring-inset mb-6 uppercase tracking-wider shadow-[0_0_24px_rgba(79,184,196,0.12)]">
      {children}
    </p>
  );
}

export function PageHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="mx-auto max-w-3xl px-6 pb-4 pt-0 text-center relative z-20">
      <h1 className="bg-gradient-to-b from-white via-[#eef5f5] to-[#a9c4c0] bg-clip-text text-5xl font-extrabold tracking-tight text-transparent sm:text-7xl !leading-[1.08]">
        {title}
      </h1>
      {subtitle && <p className="mx-auto mt-6 max-w-2xl text-lg sm:text-xl text-[var(--text-muted)] leading-relaxed">{subtitle}</p>}
    </div>
  );
}

export function Card({ children, className = "", glass = false }: { children: ReactNode; className?: string; glass?: boolean }) {
  return (
    <div
      className={`rounded-2xl ${
        glass
          ? "glass-card"
          : "border border-[var(--line)] bg-[linear-gradient(180deg,rgba(15,26,30,0.88)_0%,rgba(10,18,21,0.92)_100%)] shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
      } p-8 transition-all duration-300 hover:-translate-y-0.5 hover:border-[var(--accent-neon)]/30 hover:shadow-[0_16px_40px_-16px_rgba(79,184,196,0.16)] ${className}`}
    >
      {children}
    </div>
  );
}

export function CheckIcon() {
  return (
    <div className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--accent-neon)]/15 ring-1 ring-[var(--accent-neon)]/30 text-[var(--accent-text-safe)] shrink-0">
      <svg viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4" aria-hidden>
        <path
          fillRule="evenodd"
          d="M16.704 4.153a.75.75 0 01.143 1.052l-8 10.5a.75.75 0 01-1.127.075l-4.5-4.5a.75.75 0 011.06-1.06l3.894 3.893 7.48-9.817a.75.75 0 011.05-.143z"
          clipRule="evenodd"
        />
      </svg>
    </div>
  );
}

export function PrimaryButton({ href, children, className = "" }: { href: string; children: ReactNode; className?: string }) {
  return (
    <Link
      href={href}
      className={`inline-flex items-center justify-center rounded-xl bg-brand px-7 py-3.5 text-base font-semibold text-[#04201f] transition-all duration-200 hover:-translate-y-0.5 hover:bg-[var(--accent-neon-hover)] shadow-[0_0_28px_rgba(79,184,196,0.28)] ${className}`}
    >
      {children}
    </Link>
  );
}

export function SecondaryButton({ href, children, className = "" }: { href: string; children: ReactNode; className?: string }) {
  return (
    <Link
      href={href}
      className={`inline-flex items-center justify-center rounded-xl border border-white/15 bg-white/[0.04] px-7 py-3.5 text-base font-semibold text-[var(--foreground)] backdrop-blur-sm transition-all duration-200 hover:-translate-y-0.5 hover:border-[var(--accent-neon)]/40 hover:bg-white/[0.08] ${className}`}
    >
      {children}
    </Link>
  );
}

export function FAQItem({ question, answer }: { question: string; answer: ReactNode }) {
  return (
    <details className="group border-b border-[var(--line)] py-6 [&_summary::-webkit-details-marker]:hidden">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-4 text-lg font-semibold text-[var(--foreground)] transition-colors hover:text-[var(--accent-text-safe)]">
        {question}
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-white/10 bg-white/[0.04] text-lg text-[var(--text-muted)] transition-transform duration-200 group-open:rotate-45 group-open:border-[var(--accent-neon)]/40 group-open:text-[var(--accent-text-safe)]">
          +
        </span>
      </summary>
      <div className="mt-4 max-w-3xl text-base leading-relaxed text-[var(--text-muted)]">{answer}</div>
    </details>
  );
}

export function FAQSection({ items }: { items: { question: string; answer: ReactNode }[] }) {
  return (
    <div className="mx-auto max-w-3xl">
      {items.map((item) => (
        <FAQItem key={item.question} question={item.question} answer={item.answer} />
      ))}
    </div>
  );
}

export function TrustBadgeRow({ items }: { items: string[] }) {
  return (
    <div className="flex flex-wrap items-center justify-center gap-x-8 gap-y-3 text-sm font-medium text-[var(--text-muted)]">
      {items.map((item) => (
        <span key={item} className="inline-flex items-center gap-2.5">
          <CheckIcon />
          {item}
        </span>
      ))}
    </div>
  );
}
