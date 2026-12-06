import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { KineticHeading } from "@/components/KineticText";
import { AnimatedFAQItem } from "@/components/InteractivePrimitives";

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
    <p className="inline-flex items-center gap-2 rounded-full bg-[var(--accent-neon)]/12 px-4 py-1.5 text-xs font-mono font-semibold text-[var(--accent-text-safe)] ring-1 ring-[var(--accent-neon)]/30 ring-inset mb-6 uppercase tracking-wider shadow-[0_0_24px_rgba(79,184,196,0.14)]">
      <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-text-safe)] animate-pulse" aria-hidden />
      {children}
    </p>
  );
}

export function PageHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="mx-auto max-w-4xl px-6 pb-4 pt-0 text-center relative z-20">
      <KineticHeading
        as="h1"
        immediate
        text={title}
        className="text-4xl font-extrabold tracking-tight text-[#eef5f5] sm:text-6xl lg:text-7xl !leading-[1.08]"
      />
      {subtitle && (
        <p className="mx-auto mt-6 max-w-2xl text-lg sm:text-xl text-[var(--text-muted)] leading-relaxed">
          {subtitle}
        </p>
      )}
    </div>
  );
}

export function Card({ children, className = "", glass = false }: { children: ReactNode; className?: string; glass?: boolean }) {
  return (
    <div
      className={`rounded-2xl ${
        glass ? "glass-card" : "obsidian-panel"
      } p-8 transition-all duration-300 hover:-translate-y-1 hover:border-[var(--accent-neon)]/35 hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.12),0_20px_48px_-16px_rgba(79,184,196,0.2)] ${className}`}
    >
      {children}
    </div>
  );
}

export function CheckIcon() {
  return (
    <div className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--accent-neon)]/15 ring-1 ring-[var(--accent-neon)]/30 text-[var(--accent-text-safe)] shrink-0 shadow-[0_0_14px_rgba(79,184,196,0.15)]">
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

export function KineticArrow({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <span className={`kinetic-arrow-wrap ml-1.5 ${className}`} aria-hidden="true">
      <ArrowRight className={`kinetic-arrow-primary ${className}`} strokeWidth={2.2} />
      <ArrowRight className={`kinetic-arrow-clone ${className}`} strokeWidth={2.2} />
    </span>
  );
}

export function PrimaryButton({ href, children, className = "" }: { href: string; children: ReactNode; className?: string }) {
  return (
    <Link
      href={href}
      className={`group inline-flex items-center justify-center rounded-xl bg-gradient-to-br from-[#6ad0db] to-[#2f8b95] px-7 py-3.5 text-base font-bold text-[#04201f] transition-all duration-200 hover:-translate-y-0.5 shadow-[0_0_32px_rgba(79,184,196,0.32),inset_0_1px_0_rgba(255,255,255,0.45)] hover:shadow-[0_0_44px_rgba(79,184,196,0.48)] ${className}`}
    >
      <span>{children}</span>
      <KineticArrow />
    </Link>
  );
}

export function SecondaryButton({ href, children, className = "" }: { href: string; children: ReactNode; className?: string }) {
  return (
    <Link
      href={href}
      className={`group inline-flex items-center justify-center rounded-xl border border-white/15 bg-white/[0.04] px-7 py-3.5 text-base font-semibold text-[var(--foreground)] backdrop-blur-md shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] transition-all duration-200 hover:-translate-y-0.5 hover:border-[var(--accent-neon)]/45 hover:bg-white/[0.08] ${className}`}
    >
      {children}
    </Link>
  );
}

export function FAQItem({ question, answer }: { question: string; answer: ReactNode }) {
  return <AnimatedFAQItem question={question} answer={answer} />;
}

export function FAQSection({ items }: { items: { question: string; answer: ReactNode }[] }) {
  return (
    <div className="mx-auto max-w-3xl rounded-2xl border border-[var(--line)] bg-[linear-gradient(180deg,rgba(12,21,24,0.6)_0%,rgba(6,11,13,0.8)_100%)] px-6 sm:px-8 shadow-[inset_0_1px_0_rgba(255,255,255,0.05)]">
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
