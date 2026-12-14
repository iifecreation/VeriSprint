"use client";

import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

/* -------------------------------------------------------------------------- */
/*  Buttons (CVA variants — height 44–52px via --btn-height)                  */
/* -------------------------------------------------------------------------- */
export const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition-all duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--brand-deep)] disabled:pointer-events-none disabled:opacity-50 cursor-pointer",
  {
    variants: {
      variant: {
        primary: "bg-[#014251] text-white hover:bg-[#025b6f] shadow-xs",
        secondary: "bg-[var(--surface-raised)] text-[var(--foreground)] border border-[var(--line-strong)] hover:bg-white",
        outline: "bg-transparent text-[var(--foreground)] border border-[var(--line-strong)] hover:border-[#014251] hover:text-[#014251]",
        ghost: "bg-transparent text-[var(--text-muted)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)]",
        link: "bg-transparent text-[#014251] underline-offset-4 hover:underline px-0 h-auto min-h-0",
        cta: "bg-[#014251] text-white hover:bg-[#025b6f] rounded-full shadow-md hover:-translate-y-0.5",
        icon: "bg-[var(--surface)] text-[var(--foreground)] border border-[var(--line)] hover:border-[var(--line-strong)] p-0 w-11",
      },
      size: {
        sm: "h-10 px-3.5 text-xs",
        md: "min-h-[var(--btn-height)] px-5 text-sm",
        lg: "h-[52px] px-7 text-sm",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "md",
    },
  },
);

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  loading?: boolean;
}

export function Button({ className, variant, size, loading, disabled, children, ...props }: ButtonProps) {
  return (
    <button
      type={props.type ?? "button"}
      disabled={disabled || loading}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

/* -------------------------------------------------------------------------- */
/*  Fluid Typography (Manrope headings, Inter body & tabular numbers)         */
/* -------------------------------------------------------------------------- */
const headingScale = {
  hero: "text-[length:var(--text-hero)] leading-[1.05] tracking-[-0.035em] font-extrabold",
  page: "text-[length:var(--text-page)] leading-[1.08] tracking-[-0.03em] font-bold",
  section: "text-[length:var(--text-section)] leading-[1.12] tracking-[-0.025em] font-bold",
  subheading: "text-[length:var(--text-subheading)] leading-[1.2] tracking-[-0.02em] font-semibold",
  card: "text-[length:var(--text-card)] leading-[1.25] tracking-[-0.015em] font-semibold",
};

export function Heading({
  as: Tag = "h2",
  scale = "section",
  className,
  children,
}: {
  as?: "h1" | "h2" | "h3" | "h4";
  scale?: keyof typeof headingScale;
  className?: string;
  children: ReactNode;
}) {
  return <Tag className={cn("font-heading text-[var(--foreground)]", headingScale[scale], className)}>{children}</Tag>;
}

export function Eyebrow({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2 rounded-full border border-[#cde0e4] bg-[#eef7f8] px-3 py-1 font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-[#014251]",
        className,
      )}
    >
      {children}
    </span>
  );
}

export function Text({
  size = "body",
  muted = true,
  className,
  children,
}: {
  size?: "bodyLg" | "body" | "caption";
  muted?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const sizeClass =
    size === "bodyLg"
      ? "text-[length:var(--text-body-lg)] leading-relaxed"
      : size === "caption"
        ? "text-[length:var(--text-caption)] leading-normal"
        : "text-[length:var(--text-body)] leading-relaxed";
  return (
    <p className={cn(sizeClass, muted ? "text-[var(--text-muted)]" : "text-[var(--foreground)]", className)}>
      {children}
    </p>
  );
}

export function SectionTitle({
  eyebrow,
  title,
  description,
  align = "left",
  className,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  align?: "left" | "center";
  className?: string;
}) {
  return (
    <div className={cn(align === "center" ? "mx-auto max-w-2xl text-center" : "max-w-2xl", className)}>
      {eyebrow && <Eyebrow>{eyebrow}</Eyebrow>}
      <Heading as="h2" scale="section" className={eyebrow ? "mt-4" : undefined}>
        {title}
      </Heading>
      {description && (
        <Text size="bodyLg" className="mt-4">
          {description}
        </Text>
      )}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/*  Layout Primitives (1440px max, 1280px main, 760px article, fluid spacing) */
/* -------------------------------------------------------------------------- */
export function Container({
  width = "main",
  className,
  children,
}: {
  width?: "max" | "main" | "article";
  className?: string;
  children: ReactNode;
}) {
  const widthClass =
    width === "max"
      ? "max-w-[var(--container-max)]"
      : width === "article"
        ? "max-w-[var(--container-article)]"
        : "max-w-[var(--container-main)]";
  return <div className={cn("mx-auto w-full px-[var(--page-gutter)]", widthClass, className)}>{children}</div>;
}

export function Section({
  className,
  id,
  children,
}: {
  className?: string;
  id?: string;
  children: ReactNode;
}) {
  return (
    <section id={id} className={cn("py-[var(--section-space)]", className)}>
      {children}
    </section>
  );
}

export function Grid({
  cols = 3,
  className,
  children,
}: {
  cols?: 2 | 3 | 4;
  className?: string;
  children: ReactNode;
}) {
  const colClass =
    cols === 2
      ? "grid-cols-1 md:grid-cols-2"
      : cols === 4
        ? "grid-cols-1 sm:grid-cols-2 lg:grid-cols-4"
        : "grid-cols-1 md:grid-cols-2 lg:grid-cols-3";
  return <div className={cn("grid gap-6", colClass, className)}>{children}</div>;
}

export function Stack({ gap = "md", className, children }: { gap?: "sm" | "md" | "lg"; className?: string; children: ReactNode }) {
  const g = gap === "sm" ? "space-y-3" : gap === "lg" ? "space-y-8" : "space-y-5";
  return <div className={cn(g, className)}>{children}</div>;
}

export function SplitLayout({
  left,
  right,
  className,
}: {
  left: ReactNode;
  right: ReactNode;
  className?: string;
}) {
  return <div className={cn("grid items-center gap-10 lg:grid-cols-12", className)}><div className="lg:col-span-5">{left}</div><div className="lg:col-span-7">{right}</div></div>;
}

/* -------------------------------------------------------------------------- */
/*  Cards, Badges, KPI & Progress                                             */
/* -------------------------------------------------------------------------- */
export function DsCard({
  showcase = false,
  className,
  children,
  ...props
}: HTMLAttributes<HTMLDivElement> & { showcase?: boolean }) {
  return (
    <div
      className={cn(
        "border border-[var(--line)] bg-[var(--surface)] p-6 shadow-[var(--shadow-soft)]",
        showcase ? "rounded-[var(--radius-showcase)] p-7 sm:p-8" : "rounded-[var(--radius-card)]",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

const badgeVariants = cva("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold", {
  variants: {
    tone: {
      default: "border-[var(--line)] bg-[var(--surface-raised)] text-[var(--text-muted)]",
      brand: "border-[#cde0e4] bg-[#eef7f8] text-[#014251]",
      success: "border-emerald-200 bg-emerald-50 text-emerald-800",
      warning: "border-amber-200 bg-amber-50 text-amber-800",
      danger: "border-rose-200 bg-rose-50 text-rose-700",
    },
  },
  defaultVariants: { tone: "default" },
});

export function DsBadge({
  tone,
  className,
  children,
}: VariantProps<typeof badgeVariants> & { className?: string; children: ReactNode }) {
  return <span className={cn(badgeVariants({ tone }), className)}>{children}</span>;
}

export function MetricValue({ value, className }: { value: string | number; className?: string }) {
  return <span className={cn("font-tabular font-bold tracking-tight text-[var(--foreground)]", className)}>{value}</span>;
}

export function KpiCard({
  label,
  value,
  delta,
  deltaTone = "default",
  className,
}: {
  label: string;
  value: string | number;
  delta?: string;
  deltaTone?: "success" | "danger" | "default";
  className?: string;
}) {
  return (
    <DsCard className={cn("p-5", className)}>
      <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">{label}</p>
      <p className="mt-2 text-2xl sm:text-3xl">
        <MetricValue value={value} />
      </p>
      {delta && (
        <p
          className={cn(
            "mt-1.5 font-tabular text-xs font-medium",
            deltaTone === "success"
              ? "text-emerald-700"
              : deltaTone === "danger"
                ? "text-rose-700"
                : "text-[var(--text-muted)]",
          )}
        >
          {delta}
        </p>
      )}
    </DsCard>
  );
}

export function ProgressBar({ value, label, className }: { value: number; label?: string; className?: string }) {
  const clamped = Math.max(0, Math.min(100, value));
  return (
    <div className={cn("space-y-1.5", className)}>
      {label && (
        <div className="flex items-center justify-between text-xs">
          <span className="font-medium text-[var(--text-muted)]">{label}</span>
          <span className="font-tabular font-semibold text-[var(--foreground)]">{clamped}%</span>
        </div>
      )}
      <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-raised)]">
        <div
          className="h-full rounded-full bg-[#014251] transition-all duration-500"
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/*  Feedback & Accessibility Primitives                                       */
/* -------------------------------------------------------------------------- */
export function AlertBanner({
  tone = "default",
  title,
  children,
  className,
}: {
  tone?: "default" | "success" | "warning" | "danger";
  title?: string;
  children: ReactNode;
  className?: string;
}) {
  const styles =
    tone === "success"
      ? "border-emerald-200 bg-emerald-50 text-emerald-950"
      : tone === "warning"
        ? "border-amber-200 bg-amber-50 text-amber-950"
        : tone === "danger"
          ? "border-rose-200 bg-rose-50 text-rose-950"
          : "border-[var(--line)] bg-[var(--surface-raised)] text-[var(--foreground)]";
  return (
    <div role="status" className={cn("rounded-xl border px-4 py-3 text-sm", styles, className)}>
      {title && <p className="font-semibold">{title}</p>}
      <div className={title ? "mt-0.5 text-xs leading-relaxed opacity-90" : "text-xs leading-relaxed"}>{children}</div>
    </div>
  );
}

export function VisuallyHidden({ children }: { children: ReactNode }) {
  return <span className="sr-only">{children}</span>;
}

export function SkipLink({ href = "#main-content", children = "Skip to main content" }: { href?: string; children?: ReactNode }) {
  return (
    <a
      href={href}
      className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-lg focus:bg-[#014251] focus:px-4 py-2.5 text-sm font-semibold text-white"
    >
      {children}
    </a>
  );
}
