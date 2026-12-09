import type { ReactNode } from "react";
import Link from "next/link";
import { AlertCircle, ChevronDown, GitBranch, Lock, PackageOpen, RefreshCw } from "lucide-react";
import { API_BASE_URL } from "@/lib/config";

export function PageContainer({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={`mx-auto max-w-6xl px-6 py-8 lg:py-10 ${className}`}>{children}</div>;
}

export function PageHeader({
  title,
  subtitle,
  actions,
  icon,
  eyebrow,
  badge,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  icon?: ReactNode;
  eyebrow?: string;
  badge?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--line)] pb-6">
      <div className="flex items-start gap-3.5">
        {icon && (
          <div className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl border border-[#cde0e4] bg-gradient-to-br from-white to-[#eef5f6] text-[#014251] shadow-xs">
            {icon}
          </div>
        )}
        <div>
          {(eyebrow || badge) && (
            <div className="mb-1.5 flex flex-wrap items-center gap-2">
              {eyebrow && (
                <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-[#014251]">
                  {eyebrow}
                </span>
              )}
              {badge}
            </div>
          )}
          <h1 className="text-2xl font-semibold tracking-[-0.03em] text-[var(--foreground)] sm:text-3xl">{title}</h1>
          {subtitle && <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-[var(--text-muted)]">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
}

export function Card({
  children,
  className = "",
  glass = false,
  interactive = false,
}: {
  children: ReactNode;
  className?: string;
  glass?: boolean;
  interactive?: boolean;
}) {
  return (
    <div
      className={`rounded-2xl ${
        glass
          ? "glass-card"
          : "border border-[var(--line)] bg-[var(--surface)] shadow-[0_1px_3px_rgba(17,17,17,0.03),0_10px_24px_-14px_rgba(17,24,39,0.08)]"
      } ${interactive ? "transition-all duration-200 hover:-translate-y-0.5 hover:border-[var(--line-strong)] hover:shadow-[0_4px_14px_rgba(17,17,17,0.05),0_14px_30px_-14px_rgba(1,66,81,0.12)]" : "transition-colors"} p-6 ${className}`}
    >
      {children}
    </div>
  );
}

export function StatCard({
  label,
  value,
  accent = false,
  hint,
  icon,
  badge,
  progress,
}: {
  label: string;
  value: string | number;
  accent?: boolean;
  hint?: string;
  icon?: ReactNode;
  badge?: ReactNode;
  progress?: number | null;
}) {
  const clamped = progress !== undefined && progress !== null ? Math.max(0, Math.min(100, progress)) : null;

  return (
    <Card
      interactive
      className={
        accent
          ? "border-[#cde0e4] bg-gradient-to-br from-white via-[#fafdfe] to-[#eef5f6]"
          : "bg-gradient-to-br from-white to-[#fafafc]"
      }
    >
      <div className="flex items-start justify-between gap-3">
        <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">{label}</p>
        {icon ? (
          <div
            className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border ${
              accent ? "border-[#cde0e4] bg-[#eef5f6] text-[#014251]" : "border-[var(--line)] bg-[#f6f7fb] text-[var(--text-muted)]"
            }`}
          >
            {icon}
          </div>
        ) : (
          badge
        )}
      </div>
      <div className="mt-2.5 flex items-baseline justify-between gap-2">
        <p className={`text-3xl font-bold tabular-nums tracking-tight ${accent ? "text-[#014251]" : "text-[var(--foreground)]"}`}>
          {value}
        </p>
        {icon && badge}
      </div>
      {clamped !== null && (
        <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-raised)]" aria-hidden>
          <div
            className={`h-full rounded-full transition-all duration-500 ${
              accent ? "bg-[#014251]" : clamped >= 75 ? "bg-emerald-500" : clamped >= 50 ? "bg-amber-500" : "bg-rose-500"
            }`}
            style={{ width: `${clamped}%` }}
          />
        </div>
      )}
      {hint && <p className="mt-2 text-xs text-[var(--text-dim)]">{hint}</p>}
    </Card>
  );
}

export function MetricBar({
  value,
  max = 100,
  tone = "brand",
  className = "",
}: {
  value: number;
  max?: number;
  tone?: "brand" | "success" | "warning" | "danger";
  className?: string;
}) {
  const pct = max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  const barTone = {
    brand: "bg-[#014251]",
    success: "bg-emerald-500",
    warning: "bg-amber-500",
    danger: "bg-rose-500",
  }[tone];

  return (
    <div className={`h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-raised)] ${className}`} aria-hidden>
      <div className={`h-full rounded-full transition-all duration-500 ${barTone}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function ConfidenceRing({
  score,
  size = 88,
  label = "Score",
  dark = false,
}: {
  score: number | null;
  size?: number;
  label?: string;
  dark?: boolean;
}) {
  const strokeWidth = 8;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const clamped = score === null ? 0 : Math.max(0, Math.min(100, score));
  const dashOffset = circumference - (clamped / 100) * circumference;

  const strokeColor =
    score === null
      ? dark
        ? "#3f4454"
        : "#cbd5e1"
      : score >= 75
        ? "#10b981"
        : score >= 50
          ? "#f59e0b"
          : "#f43f5e";

  return (
    <div className="relative inline-flex shrink-0 items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90" aria-hidden>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={dark ? "rgba(255,255,255,0.12)" : "#e7e9f0"}
          strokeWidth={strokeWidth}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={strokeColor}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          className="transition-all duration-700 ease-out"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className={`font-mono text-lg font-bold tabular-nums leading-none ${dark ? "text-white" : "text-[var(--foreground)]"}`}>
          {score !== null ? score : "—"}
        </span>
        <span className={`mt-0.5 font-mono text-[9px] uppercase tracking-wider ${dark ? "text-slate-400" : "text-[var(--text-dim)]"}`}>
          {label}
        </span>
      </div>
    </div>
  );
}

export function Badge({ children, tone = "default" }: { children: ReactNode; tone?: "default" | "success" | "danger" | "warning" | "brand" }) {
  const toneClass = {
    default: "border border-[#e2e5ef] bg-[#f2f4f8] text-[#52576b]",
    success: "border border-emerald-200 bg-emerald-50 text-emerald-800",
    danger: "border border-rose-200 bg-rose-50 text-rose-800",
    warning: "border border-amber-200 bg-amber-50 text-amber-800",
    brand: "border border-[#cde0e4] bg-[#eef5f6] text-[#014251]",
  }[tone];
  return <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${toneClass}`}>{children}</span>;
}

export function PrimaryButton({
  children,
  onClick,
  href,
  type = "button",
  className = "",
  disabled = false,
}: {
  children: ReactNode;
  onClick?: () => void;
  href?: string;
  type?: "button" | "submit";
  className?: string;
  disabled?: boolean;
}) {
  const cls = `inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-[#014251] px-4 text-sm font-semibold text-white transition-all hover:bg-[#025b6f] hover:-translate-y-0.5 active:scale-[0.99] disabled:opacity-50 disabled:hover:translate-y-0 shadow-xs cursor-pointer disabled:cursor-not-allowed ${className}`;
  if (href) {
    return (
      <Link href={href} className={cls}>
        {children}
      </Link>
    );
  }
  return (
    <button type={type} onClick={onClick} disabled={disabled} className={cls}>
      {children}
    </button>
  );
}

export function SecondaryButton({
  children,
  onClick,
  href,
  type = "button",
  className = "",
  disabled = false,
}: {
  children: ReactNode;
  onClick?: () => void;
  href?: string;
  type?: "button" | "submit";
  className?: string;
  disabled?: boolean;
}) {
  const cls = `inline-flex h-10 items-center justify-center gap-2 rounded-xl border border-[var(--line-strong)] bg-[var(--surface)] px-4 text-sm font-semibold text-[var(--foreground)] shadow-2xs transition-colors hover:bg-[var(--surface-raised)] disabled:opacity-50 disabled:hover:bg-[var(--surface)] cursor-pointer disabled:cursor-not-allowed ${className}`;
  if (href) {
    return disabled ? (
      <span className={`${cls} cursor-not-allowed opacity-50`}>{children}</span>
    ) : (
      <Link href={href} className={cls}>
        {children}
      </Link>
    );
  }
  return (
    <button type={type} onClick={onClick} disabled={disabled} className={cls}>
      {children}
    </button>
  );
}

export function GhostButton({ children, onClick, className = "" }: { children: ReactNode; onClick?: () => void; className?: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center justify-center gap-1.5 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3 py-1.5 text-xs font-semibold text-[var(--text-muted)] transition-colors hover:border-[var(--line-strong)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)] cursor-pointer ${className}`}
    >
      {children}
    </button>
  );
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`h-10 rounded-xl border border-[var(--line-strong)] bg-[var(--surface)] px-3.5 text-sm text-[var(--foreground)] shadow-2xs placeholder:text-[var(--text-dim)] focus:border-[var(--accent-neon-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-neon)]/25 ${props.className ?? ""}`}
    />
  );
}

export function Select({
  className = "",
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <div className="relative inline-flex items-center">
      <select
        {...props}
        className={`h-10 appearance-none rounded-xl border border-[var(--line-strong)] bg-[var(--surface)] pl-3.5 pr-9 text-sm font-medium text-[var(--foreground)] shadow-2xs transition-colors hover:border-[#b9c0d4] focus:border-[var(--accent-neon-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-neon)]/25 disabled:opacity-60 cursor-pointer ${className}`}
      >
        {children}
      </select>
      <ChevronDown className="pointer-events-none absolute right-3 h-4 w-4 text-[var(--text-dim)]" aria-hidden />
    </div>
  );
}

export function DataTableWrapper({ label, children, className = "" }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div
      tabIndex={0}
      role="region"
      aria-label={label}
      className={`table-wrapper rounded-2xl border border-[var(--line)] bg-[var(--surface)] shadow-[0_1px_3px_rgba(17,17,17,0.03),0_10px_24px_-14px_rgba(17,24,39,0.08)] ${className}`}
    >
      {children}
    </div>
  );
}

export function FeatureDisabledState({
  feature,
  description,
}: {
  feature: string;
  description?: string;
}) {
  return (
    <div className="flex flex-col items-start justify-between gap-4 rounded-2xl border border-dashed border-[var(--line-strong)] bg-[#fafbfd] p-5 sm:flex-row sm:items-center">
      <div className="flex items-start gap-3.5">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[var(--line)] bg-white text-[var(--text-dim)] shadow-2xs">
          <Lock className="h-4 w-4" aria-hidden />
        </div>
        <div>
          <p className="text-sm font-semibold text-[var(--foreground)]">{feature} is not enabled for this workspace</p>
          <p className="mt-0.5 text-xs leading-relaxed text-[var(--text-muted)]">
            {description ?? "An operator can activate this module per workspace from Operator Console → Feature Flags."}
          </p>
        </div>
      </div>
      <Badge>Flag off</Badge>
    </div>
  );
}

export function ConnectRepoPrompt({ context }: { context: string }) {
  return (
    <EmptyState
      icon={<GitBranch className="h-5 w-5" aria-hidden />}
      title="Select or connect a repository"
      body={`Connect a GitHub repository in this workspace to view ${context}.`}
      action={
        <a
          href={`${API_BASE_URL}/github/install`}
          className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-[#014251] px-4 text-sm font-semibold text-white shadow-xs transition-all hover:-translate-y-0.5 hover:bg-[#025b6f]"
        >
          <GitBranch className="h-4 w-4" aria-hidden />
          Install GitHub App →
        </a>
      }
    />
  );
}

export function EmptyState({
  title,
  body,
  action,
  icon,
}: {
  title: string;
  body?: string;
  action?: React.ReactNode;
  icon?: React.ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-[var(--line-strong)] bg-gradient-to-b from-white to-[#fafbfd] p-10 text-center shadow-xs">
      <div className="mx-auto mb-3.5 flex h-12 w-12 items-center justify-center rounded-2xl border border-[#cde0e4] bg-[#eef5f6]/70 text-[#014251]">
        {icon ?? <PackageOpen className="h-5 w-5" aria-hidden />}
      </div>
      <p className="font-semibold text-[var(--foreground)]">{title}</p>
      {body && <p className="mx-auto mt-1.5 max-w-md text-sm leading-relaxed text-[var(--text-muted)]">{body}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title = "Couldn't load data",
  message,
  onRetry,
}: {
  title?: string;
  message?: string | null;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col gap-4 rounded-2xl border border-rose-200 bg-rose-50/85 p-5 text-left sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rose-100 text-rose-700">
          <AlertCircle className="h-5 w-5" aria-hidden />
        </div>
        <div>
          <p className="text-sm font-semibold text-rose-900">{title}</p>
          <p className="mt-0.5 text-xs leading-relaxed text-rose-800">
            {message || "The API didn't respond cleanly. Check your connection or try again in a moment."}
          </p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-xl border border-rose-300 bg-white px-3.5 text-xs font-semibold text-rose-900 transition-colors hover:bg-rose-100 cursor-pointer"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden />
          <span>Retry</span>
        </button>
      )}
    </div>
  );
}

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="inline-flex items-center gap-2.5 rounded-full border border-[var(--line)] bg-white px-3.5 py-1.5 font-mono text-xs text-[var(--text-dim)] shadow-xs">
      <span className="inline-block h-2.5 w-2.5 animate-pulse rounded-full bg-[#014251]" />
      <span>{label}</span>
    </div>
  );
}
