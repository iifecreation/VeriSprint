import { AlertTriangle, Ban, CheckCircle2, HelpCircle, MinusCircle, XCircle } from "lucide-react";

export type VerdictStatus =
  | "verified"
  | "partial"
  | "contradicted"
  | "missing"
  | "inconclusive"
  | "blocked"
  | "not_assessed";

const CONFIG: Record<
  VerdictStatus,
  { label: string; className: string; Icon: typeof CheckCircle2 }
> = {
  verified: {
    label: "Verified",
    className: "bg-[var(--vs-verified-bg)] text-[var(--vs-verified)] border-[var(--vs-verified)]/20",
    Icon: CheckCircle2,
  },
  partial: {
    label: "Partial",
    className: "bg-[var(--vs-warning-bg)] text-[var(--vs-warning)] border-[var(--vs-warning)]/25",
    Icon: AlertTriangle,
  },
  blocked: {
    label: "Blocked",
    className: "bg-[var(--vs-warning-bg)] text-[var(--vs-warning)] border-[var(--vs-warning)]/25",
    Icon: Ban,
  },
  contradicted: {
    label: "Contradicted",
    className: "bg-[var(--vs-danger-bg)] text-[var(--vs-danger)] border-[var(--vs-danger)]/25",
    Icon: XCircle,
  },
  missing: {
    label: "Missing",
    className: "bg-[var(--vs-danger-bg)] text-[var(--vs-danger)] border-[var(--vs-danger)]/25",
    Icon: MinusCircle,
  },
  inconclusive: {
    label: "Inconclusive",
    className: "bg-[var(--vs-neutral-bg)] text-[var(--vs-neutral)] border-[var(--vs-neutral)]/20",
    Icon: HelpCircle,
  },
  not_assessed: {
    label: "Not assessed",
    className: "bg-[var(--vs-neutral-bg)] text-[var(--vs-neutral)] border-[var(--vs-neutral)]/20",
    Icon: HelpCircle,
  },
};

export function VerdictBadge({ status }: { status: VerdictStatus }) {
  const { label, className, Icon } = CONFIG[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${className}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
