"use client";

import { use, useCallback, useEffect, useState } from "react";
import { Download, Printer } from "lucide-react";
import { api, type PublicPortalReport } from "@/lib/api";
import { PanelGridSkeleton } from "@/components/Skeletons";
import { RichText } from "@/components/RichText";
import { FadeIn } from "@/components/Reveal";
import { Badge, Card, ErrorState } from "@/components/ui";

/**
 * Client Proof-of-Work Portal (spec Section 5.2) — public, unauthenticated,
 * white-labeled. No login sharing needed, no raw code shown. Deliberately
 * NOT styled with VeriSprint's own brand accent — this page wears the agency's
 * own branding (logo, primary_color_hex), which is the whole point of
 * white-labeling it.
 */
export default function PublicPortalPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const [report, setReport] = useState<PublicPortalReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadReport = useCallback(() => {
    setLoading(true);
    setError(null);
    api
      .getPublicPortalReport(token)
      .then(setReport)
      .catch(() => setError("This link is invalid or has expired."))
      .finally(() => setLoading(false));
  }, [token]);

  useEffect(() => {
    queueMicrotask(loadReport);
  }, [loadReport]);

  if (error) {
    return (
      <div className="mx-auto flex min-h-screen max-w-lg flex-col items-center justify-center px-6">
        <ErrorState title="Portal unavailable" message={error} onRetry={loadReport} />
      </div>
    );
  }

  if (loading || !report) {
    return (
      <div className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center px-6 py-14">
        <PanelGridSkeleton count={1} />
      </div>
    );
  }

  const accent = report.branding.primary_color_hex;

  return (
    <div className="min-h-screen bg-[var(--background)]">
      <header className="border-b border-[var(--line)] bg-[var(--surface)] px-6 py-5 print:border-b-0 print:py-3" style={{ borderTopColor: accent, borderTopWidth: 4 }}>
        <div className="mx-auto flex max-w-2xl items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            {report.branding.logo_url?.startsWith("https://") && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={report.branding.logo_url} alt={report.branding.name} className="h-8 w-8 rounded-lg object-cover" />
            )}
            <span className="font-bold text-[var(--foreground)]">{report.branding.name}</span>
          </div>
          {report.status === "ready" && (
            <div className="flex gap-2 print:hidden">
              {report.pdf_available && (
                <a href={api.publicPortalPdfUrl(token)} className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-strong)] bg-white px-3.5 py-1.5 text-xs font-semibold text-[var(--foreground)] shadow-xs transition-colors hover:bg-[var(--surface-raised)] cursor-pointer print:hidden">
                  <Download className="h-3.5 w-3.5" aria-hidden />
                  Download PDF
                </a>
              )}
              <button type="button" onClick={() => window.print()} className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-strong)] bg-white px-3.5 py-1.5 text-xs font-semibold text-[var(--foreground)] shadow-xs transition-colors hover:bg-[var(--surface-raised)] cursor-pointer print:hidden">
                <Printer className="h-3.5 w-3.5" aria-hidden />
                Print
              </button>
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto max-w-2xl px-6 py-14 print:max-w-none print:px-0 print:py-4">
        <FadeIn>
          <Card className="p-8 print:border-0 print:p-0 print:shadow-none">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h1 className="text-2xl font-bold text-[var(--foreground)]">{report.title}</h1>
                {report.period_start && report.period_end && (
                  <p className="mt-1.5 text-sm text-[var(--text-dim)]">
                    {new Date(report.period_start).toLocaleDateString()} – {new Date(report.period_end).toLocaleDateString()}
                  </p>
                )}
              </div>
              <Badge tone={report.status === "ready" ? "success" : report.status === "failed" ? "danger" : "warning"}>
                {report.status}
              </Badge>
            </div>

            {report.status === "generating" && (
              <p className="mt-8 text-sm text-[var(--text-dim)]">This summary is still being prepared — check back shortly.</p>
            )}
            {report.status === "failed" && <p className="mt-8 text-sm text-rose-600">This summary couldn&apos;t be generated. Contact your agency contact.</p>}
            {report.status === "ready" && (
              <RichText text={report.summary_text ?? ""} className="mt-8 text-[var(--text-muted)]" />
            )}
          </Card>
        </FadeIn>

        <p className="mt-8 text-center text-xs text-[var(--text-dim)]">
          Prepared by {report.branding.name} with VeriSprint. The status above is the report&apos;s verdict; it isn&apos;t an endorsement.
        </p>
      </main>
    </div>
  );
}
