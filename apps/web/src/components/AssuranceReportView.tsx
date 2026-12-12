import type { AssuranceReportSnapshot, ReportSeverity } from "@/lib/api";
import { Badge } from "@/components/ui";

const SEVERITIES: ReportSeverity[] = ["critical", "high", "medium", "low"];
const STATUS_TONE: Record<string, "success" | "warning" | "danger" | "default"> = {
  verified: "success",
  partial: "warning",
  missing: "danger",
  contradicted: "danger",
  inconclusive: "default",
  unverifiable: "default",
  not_checked: "default",
};

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : "Never";
}
function usd(n: number | null): string | null {
  return n === null ? null : n.toLocaleString(undefined, { style: "currency", currency: "USD" });
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-t border-[var(--line)] pt-5" aria-label={title}>
      <h3 className="text-sm font-semibold text-[var(--foreground)]">{title}</h3>
      <div className="mt-3 text-sm text-[var(--text-muted)]">{children}</div>
    </section>
  );
}

/** Renders one frozen report version. Every number comes from the stored snapshot. */
export function AssuranceReportView({ snapshot }: { snapshot: AssuranceReportSnapshot }) {
  const es = snapshot.executive_summary;
  const sc = snapshot.scope;
  const scope: [string, string | null][] = [
    ["Project", sc.project],
    ["Milestone", sc.milestone],
    ["Contractor", sc.contractor],
    ["Contract value", usd(sc.contract_value_usd)],
    ["Milestone amount", usd(sc.milestone_amount_usd)],
    ["Repository", sc.repository],
    ["Staging URL", sc.staging_url],
    ["Static audit", when(sc.static_audit_at)],
    ["Runtime audit", when(sc.runtime_audit_at)],
  ];
  return (
    <div className="space-y-5">
      <section aria-label="Executive summary">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="default">{es.readiness_label}</Badge>
          <span className="font-mono text-xs text-[var(--text-dim)]">{es.coverage_pct}% of requirements verified</span>
        </div>
        <p className="mt-3 text-sm leading-relaxed text-[var(--foreground)]">{es.text}</p>
      </section>

      <Section title="Scope">
        <dl className="grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-2">
          {scope
            .filter(([, v]) => v)
            .map(([k, v]) => (
              <div key={k} className="flex gap-2 text-xs">
                <dt className="w-32 shrink-0 text-[var(--text-dim)]">{k}</dt>
                <dd className="break-all text-[var(--foreground)]">{v}</dd>
              </div>
            ))}
        </dl>
      </Section>

      <Section title="Requirements">
        <table className="w-full text-xs" aria-label="Requirement status">
          <thead>
            <tr className="text-left text-[var(--text-dim)]">
              <th className="py-1.5 pr-3">Key</th>
              <th className="py-1.5 pr-3">Requirement</th>
              <th className="py-1.5 pr-3">Status</th>
              <th className="py-1.5">Evidence</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--line)]">
            {snapshot.requirements.map((r) => (
              <tr key={r.key} className="align-top">
                <td className="py-2 pr-3 font-mono">{r.key}</td>
                <td className="py-2 pr-3 text-[var(--foreground)]">
                  {r.title} <span className="text-[var(--text-dim)]">({r.priority})</span>
                </td>
                <td className="py-2 pr-3">
                  <Badge tone={STATUS_TONE[r.status] ?? "default"}>{r.status_label}</Badge>
                  {r.confidence && <span className="ml-1 text-[var(--text-dim)]">{r.confidence} confidence</span>}
                </td>
                <td className="py-2">
                  {r.rationale || "—"}
                  {r.matched_files.length > 0 && (
                    <span className="block font-mono text-[11px] text-[var(--text-dim)]">{r.matched_files.join(", ")}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section title="Findings by severity">
        {SEVERITIES.map((sev) => (
          <div key={sev} className="mb-3">
            <p className="text-xs font-semibold capitalize text-[var(--foreground)]">
              {sev} ({snapshot.findings[sev].length})
            </p>
            <ul className="mt-1 space-y-1.5">
              {snapshot.findings[sev].map((f, i) => (
                <li key={`${sev}-${i}`} className="text-xs">
                  <span className="font-medium text-[var(--foreground)]">{f.title}</span>
                  {f.file_path && <span className="ml-1 font-mono text-[var(--text-dim)]">{f.file_path}</span>}
                  <span className="block">{f.description}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </Section>

      <Section title="Not verified">
        {snapshot.unverified_areas.length === 0 ? (
          <p className="text-xs">Nothing outstanding.</p>
        ) : (
          <ul className="list-disc space-y-1 pl-5 text-xs">
            {snapshot.unverified_areas.map((u) => (
              <li key={u}>{u}</li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Remediation">
        {snapshot.remediation.length === 0 ? (
          <p className="text-xs">Nothing outstanding.</p>
        ) : (
          <ul className="space-y-1.5 text-xs">
            {snapshot.remediation.map((r, i) => (
              <li key={i}>
                <span className="font-mono uppercase text-[var(--text-dim)]">{r.priority}</span>{" "}
                <span className="font-medium text-[var(--foreground)]">{r.item}</span>: {r.action}
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Sign-off">
        <p className="text-xs">
          Status: <span className="font-medium text-[var(--foreground)]">{snapshot.sign_off.status.replace(/_/g, " ")}</span>
          {snapshot.sign_off.approved_by && ` by ${snapshot.sign_off.approved_by}, ${when(snapshot.sign_off.approved_at)}`}
        </p>
        {snapshot.sign_off.history.length > 0 && (
          <ul className="mt-2 space-y-1 text-xs">
            {snapshot.sign_off.history.map((h, i) => (
              <li key={i}>
                {when(h.at)}: {h.decision.replace(/_/g, " ")} by {h.by}
                {h.notes ? ` (${h.notes})` : ""}
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
