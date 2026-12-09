import type { CSSProperties, ReactNode } from "react";

export function Card({
  children,
  className = "",
  glass = true,
  style,
}: {
  children: ReactNode;
  className?: string;
  glass?: boolean;
  style?: CSSProperties;
}) {
  return (
    <div
      style={style}
      className={`rounded-2xl p-6 transition-all ${
        glass
          ? "glass-card hover:border-[var(--accent-neon)]/30"
          : "border border-[var(--line)] bg-[var(--panel-bg)] hover:border-[var(--line-strong)]"
      } ${className}`}
    >
      {children}
    </div>
  );
}

export function StatCard({
  label,
  value,
  sublabel,
  accent = false,
  trend,
  icon,
}: {
  label: string;
  value: string | number;
  sublabel?: string;
  accent?: boolean;
  trend?: { value: string; positive?: boolean };
  icon?: ReactNode;
}) {
  return (
    <Card className={accent ? "ring-1 ring-[#014251]/25 bg-gradient-to-br from-white to-[#f4f8f9]" : ""}>
      <div className="flex items-start justify-between">
        <p className="text-xs font-mono font-semibold uppercase tracking-wider text-[var(--text-dim)]">{label}</p>
        {icon && (
          <div className={`flex h-8 w-8 items-center justify-center rounded-lg ${accent ? "bg-[#eef5f6] text-[#014251]" : "bg-[#f2f4f8] text-[var(--text-muted)]"}`}>
            {icon}
          </div>
        )}
      </div>
      <div className="mt-3 flex items-baseline gap-2">
        <p className={`text-3xl font-bold font-mono tabular-nums tracking-tight ${accent ? "text-[#014251]" : "text-[var(--foreground)]"}`}>
          {value}
        </p>
        {trend && (
          <span className={`text-xs font-mono font-semibold ${trend.positive ? "text-emerald-700" : "text-rose-700"}`}>
            {trend.value}
          </span>
        )}
      </div>
      {sublabel && <p className="mt-1.5 text-xs text-[var(--text-dim)]">{sublabel}</p>}
    </Card>
  );
}

export function Badge({
  children,
  tone,
  variant,
  size = "md",
}: {
  children: ReactNode;
  tone?: "default" | "success" | "danger" | "warning" | "purple" | "blue" | "accent";
  variant?: "default" | "success" | "danger" | "warning" | "purple" | "blue" | "accent";
  size?: "sm" | "md";
}) {
  const resolvedTone = (variant || tone || "default") as string;
  const toneClass = {
    default: "bg-[#f2f4f8] text-[#52576b] border-[#e2e5ef]",
    accent: "bg-[#eef5f6] text-[#014251] border-[#cde0e4]",
    success: "bg-emerald-50 text-emerald-800 border-emerald-200",
    danger: "bg-rose-50 text-rose-800 border-rose-200",
    warning: "bg-amber-50 text-amber-800 border-amber-200",
    purple: "bg-indigo-50 text-indigo-800 border-indigo-200",
    blue: "bg-sky-50 text-sky-800 border-sky-200",
  }[resolvedTone] ?? "bg-[#f2f4f8] text-[#52576b] border-[#e2e5ef]";

  const sizeClass = size === "sm" ? "px-2 py-0.5 text-[10px]" : "px-2.5 py-1 text-xs";

  return (
    <span className={`inline-flex items-center font-mono font-medium rounded-full border ${sizeClass} ${toneClass}`}>
      {children}
    </span>
  );
}

export function PrimaryButton({
  children,
  onClick,
  type = "button",
  className = "",
  disabled = false,
}: {
  children: ReactNode;
  onClick?: () => void;
  type?: "button" | "submit";
  className?: string;
  disabled?: boolean;
}) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center justify-center gap-2 rounded-xl bg-[#014251] px-5 py-2.5 text-sm font-semibold text-white transition-all hover:bg-[#025b6f] hover:-translate-y-0.5 active:scale-[0.98] disabled:opacity-50 disabled:hover:translate-y-0 shadow-xs cursor-pointer disabled:cursor-not-allowed ${className}`}
    >
      {children}
    </button>
  );
}

export function GhostButton({
  children,
  onClick,
  className = "",
  disabled = false,
}: {
  children: ReactNode;
  onClick?: () => void;
  className?: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center justify-center gap-1.5 rounded-xl border border-[var(--line)] bg-[var(--surface)]/60 px-3.5 py-1.5 text-xs font-semibold text-[var(--foreground)] transition-all hover:border-[var(--accent-neon)]/40 hover:bg-[var(--line)]/50 active:scale-[0.98] disabled:opacity-50 cursor-pointer disabled:cursor-not-allowed ${className}`}
    >
      {children}
    </button>
  );
}

export function DangerButton({
  children,
  onClick,
  className = "",
  disabled = false,
}: {
  children: ReactNode;
  onClick?: () => void;
  className?: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center justify-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-1.5 text-xs font-semibold text-rose-800 transition-all hover:bg-rose-100 active:scale-[0.98] disabled:opacity-50 cursor-pointer disabled:cursor-not-allowed ${className}`}
    >
      {children}
    </button>
  );
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`rounded-xl border border-[var(--line)] bg-[var(--panel-bg)]/80 px-3.5 py-2 text-sm text-[var(--foreground)] placeholder:text-[var(--text-dim)] focus:border-[var(--accent-neon)] focus:ring-1 focus:ring-[var(--accent-neon)]/30 focus:outline-none transition-all ${
        props.className ?? ""
      }`}
    />
  );
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={`rounded-xl border border-[var(--line)] bg-[var(--panel-bg)]/80 px-3.5 py-2 text-sm text-[var(--foreground)] focus:border-[var(--accent-neon)] focus:ring-1 focus:ring-[var(--accent-neon)]/30 focus:outline-none transition-all ${
        props.className ?? ""
      }`}
    >
      {props.children}
    </select>
  );
}

export function Spinner({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg className={`animate-spin text-current ${className}`} viewBox="0 0 24 24" fill="none">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path
        className="opacity-75"
        fill="currentColor"
        d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
      />
    </svg>
  );
}
