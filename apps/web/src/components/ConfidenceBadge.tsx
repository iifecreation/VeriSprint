export function ConfidenceBadge({ score }: { score: number | null }) {
  if (score === null) {
    return (
      <span className="inline-flex items-center rounded-full border border-[#e2e5ef] bg-[#f2f4f8] px-2.5 py-0.5 text-xs font-semibold text-[var(--text-dim)]">
        No evidence yet
      </span>
    );
  }

  const tone =
    score >= 75
      ? "border border-emerald-200 bg-emerald-50 text-emerald-800"
      : score >= 50
        ? "border border-amber-200 bg-amber-50 text-amber-800"
        : "border border-rose-200 bg-rose-50 text-rose-800";

  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 font-mono text-xs font-bold ${tone}`}>
      {score}/100 confidence
    </span>
  );
}
