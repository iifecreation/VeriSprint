import { ShieldAlert, ShieldCheck, ShieldQuestion } from "lucide-react";

export function ConfidenceBadge({ score }: { score: number | null }) {
  if (score === null) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-[#e2e5ef] bg-[#f2f4f8] px-2.5 py-1 text-xs font-semibold text-[var(--text-dim)]">
        <ShieldQuestion className="h-3.5 w-3.5" aria-hidden />
        <span>No evidence yet</span>
      </span>
    );
  }

  const tone =
    score >= 75
      ? "border-emerald-200 bg-emerald-50 text-emerald-800"
      : score >= 50
        ? "border-amber-200 bg-amber-50 text-amber-800"
        : "border-rose-200 bg-rose-50 text-rose-800";

  const Icon = score >= 75 ? ShieldCheck : ShieldAlert;

  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-xs font-bold ${tone}`}>
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden />
      <span>{score}/100</span>
    </span>
  );
}
