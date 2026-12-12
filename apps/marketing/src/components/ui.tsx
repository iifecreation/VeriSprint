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
  allowSticky = false,
}: {
  children: ReactNode;
  className?: string;
  variant?: "default" | "sky" | "dark";
  innerClassName?: string;
  background?: ReactNode;
  id?: string;
  allowSticky?: boolean;
}) {
  const bgClass =
    variant === "sky"
      ? "bg-sky-gradient"
      : variant === "dark"
      ? "bg-dark-section"
      : "bg-[var(--background)]";
  return (
    <section id={id} className={`relative ${allowSticky ? "overflow-x-clip" : "overflow-hidden"} ${bgClass} ${className}`}>
      {background}
      <div className={`mx-auto max-w-7xl px-6 relative z-10 ${innerClassName ?? "py-20 sm:py-24"}`}>{children}</div>
    </section>
  );
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return (
    <p className="inline-flex items-center gap-2 rounded-full border border-[var(--line-strong)] bg-white px-4 py-1.5 text-xs font-mono font-semibold text-[#014251] shadow-xs mb-6 uppercase tracking-wider">
      <span className="h-1.5 w-1.5 rounded-full bg-[#0d9488]" aria-hidden />
      {children}
    </p>
  );
}

export function PageHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="mx-auto max-w-4xl px-6 pb-4 pt-4 text-center relative z-20">
      <KineticHeading
        as="h1"
        immediate
        text={title}
        className="text-4xl font-semibold tracking-[-0.035em] text-[#111111] sm:text-6xl lg:text-[68px] !leading-[1.04]"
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
      className={`rounded-3xl ${
        glass ? "glass-card" : "studio-card"
      } p-8 transition-all duration-300 hover:-translate-y-1 hover:border-[#cfd4e2] hover:shadow-[0_20px_44px_-14px_rgba(17,24,39,0.1)] ${className}`}
    >
      {children}
    </div>
  );
}

export function CheckIcon() {
  return (
    <div className="flex h-6 w-6 items-center justify-center rounded-full bg-teal-50 ring-1 ring-teal-200 text-[#0f766e] shrink-0">
      <svg viewBox="0 0 20 20" fill="currentColor" className="h-3.5 w-3.5" aria-hidden>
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
      className={`group inline-flex items-center justify-center rounded-full bg-[#111111] px-7 py-3.5 text-base font-semibold text-white shadow-[0_8px_24px_rgba(17,17,17,0.16)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-[#014251] hover:shadow-[0_14px_30px_rgba(1,66,81,0.26)] ${className}`}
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
      className={`group inline-flex items-center justify-center rounded-full border border-[#d6dae6] bg-white px-7 py-3.5 text-base font-semibold text-[#111111] shadow-xs transition-all duration-200 hover:-translate-y-0.5 hover:border-[#111111]/30 hover:bg-[#f4f5f9] ${className}`}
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
    <div className="mx-auto max-w-3xl rounded-3xl border border-[var(--line)] bg-white px-6 sm:px-8 shadow-[0_8px_28px_rgba(170,169,193,0.12)]">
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

/** R17: every product mockup with figures says it's example data, so no
 * reader takes a sample score or hour count as a customer result. */
export function ExampleBadge({ className = "", tone = "light" }: { className?: string; tone?: "light" | "dark" }) {
  const colours = tone === "dark" ? "border-white/20 bg-white/10 text-white/80" : "border-[#e7e9f0] bg-white text-[var(--text-dim)]";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider ${colours} ${className}`}
    >
      Example data
    </span>
  );
}
