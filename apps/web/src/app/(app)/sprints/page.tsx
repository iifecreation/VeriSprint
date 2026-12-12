"use client";

import { useCallback, useEffect, useState } from "react";
import { Plus, RefreshCw, Timer, TrendingUp } from "lucide-react";
import { api, type Burndown, type DeliveryAccuracyReport, type DeliveryForecast, type Sprint } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { PanelGridSkeleton, SkeletonBox } from "@/components/Skeletons";
import { DeliveryRiskMatrix } from "@/components/SEICharts";
import { FadeIn } from "@/components/Reveal";
import {
  Badge,
  Card,
  ConnectRepoPrompt,
  EmptyState,
  ErrorState,
  Input,
  MetricBar,
  PageContainer,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  Select,
} from "@/components/ui";

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}
function daysAgoISO(days: number) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

/** Sprints + Confidence-Weighted Burndown (spec Section 5.7). */
export default function SprintsPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [sprints, setSprints] = useState<Sprint[]>([]);
  const [sprintsLoading, setSprintsLoading] = useState(false);
  const [sprintsError, setSprintsError] = useState<string | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  const [selectedSprintId, setSelectedSprintId] = useState<string | null>(null);
  const [burndown, setBurndown] = useState<Burndown | null>(null);
  const [burndownLoading, setBurndownLoading] = useState(false);
  const [burndownError, setBurndownError] = useState<string | null>(null);
  const [forecast, setForecast] = useState<DeliveryForecast | null>(null);
  const [forecastStatus, setForecastStatus] = useState<"idle" | "loading" | "error">("idle");
  const [forecastEnabled, setForecastEnabled] = useState<boolean | null>(null);
  const [accuracy, setAccuracy] = useState<DeliveryAccuracyReport | null>(null);
  const [accuracyStatus, setAccuracyStatus] = useState<"idle" | "loading" | "error">("idle");
  const [accuracyEnabled, setAccuracyEnabled] = useState<boolean | null>(null);

  const [name, setName] = useState("");
  const [start, setStart] = useState(daysAgoISO(14));
  const [end, setEnd] = useState(todayISO());
  const [ticketKeys, setTicketKeys] = useState("");

  const refreshSprints = useCallback(async () => {
    if (!repoId) return;
    setSprintsLoading(true);
    setSprintsError(null);
    setSelectedSprintId(null);
    setBurndown(null);
    try {
      const data = await api.listSprints(repoId);
      setSprints(data);
      if (data.length > 0) setSelectedSprintId(data[0].id);
    } catch {
      setSprintsError("Couldn't load sprints for this repository.");
    } finally {
      setSprintsLoading(false);
    }
  }, [repoId]);

  const refreshBurndown = useCallback(async (id: string) => {
    setBurndownLoading(true);
    setBurndownError(null);
    try {
      setBurndown(await api.getBurndown(id));
    } catch {
      setBurndownError("Couldn't load sprint burndown data.");
    } finally {
      setBurndownLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      refreshSprints();
    });
  }, [refreshSprints]);

  const handleForecast = useCallback(async () => {
    if (!selectedSprintId) return;
    setForecastStatus("loading");
    try {
      setForecast(await api.getDeliveryForecast(selectedSprintId));
      setForecastStatus("idle");
    } catch {
      setForecastStatus("error");
    }
  }, [selectedSprintId]);

  const handleAccuracy = useCallback(async () => {
    if (!selectedSprintId) return;
    setAccuracyStatus("loading");
    try {
      setAccuracy(await api.getDeliveryAccuracy(selectedSprintId));
      setAccuracyStatus("idle");
    } catch {
      setAccuracyStatus("error");
    }
  }, [selectedSprintId]);

  useEffect(() => {
    queueMicrotask(() => {
      if (selectedSprintId) {
        refreshBurndown(selectedSprintId);
      }
      setForecast(null);
      setAccuracy(null);
    });
  }, [selectedSprintId, refreshBurndown]);

  useEffect(() => {
    if (selectedSprintId && forecastEnabled) {
      queueMicrotask(() => {
        handleForecast();
      });
    }
  }, [selectedSprintId, forecastEnabled, handleForecast]);

  useEffect(() => {
    if (selectedSprintId && accuracyEnabled) {
      queueMicrotask(() => {
        handleAccuracy();
      });
    }
  }, [selectedSprintId, accuracyEnabled, handleAccuracy]);

  useEffect(() => {
    api
      .resolvedFeatureFlags(["delivery_forecast", "delivery_accuracy"])
      .then((r) => {
        setForecastEnabled(r.flags.delivery_forecast ?? false);
        setAccuracyEnabled(r.flags.delivery_accuracy ?? false);
      })
      .catch(() => {
        setForecastEnabled(false);
        setAccuracyEnabled(false);
      });
  }, []);

  async function handleCreate() {
    if (!repoId || !name.trim()) return;
    setCreateError(null);
    try {
      const sprint = await api.createSprint({
        repo_id: repoId,
        name: name.trim(),
        start_date: `${start}T00:00:00Z`,
        end_date: `${end}T23:59:59Z`,
        planned_ticket_keys: ticketKeys.split(",").map((k) => k.trim()).filter(Boolean),
      });
      setName("");
      setTicketKeys("");
      await refreshSprints();
      setSelectedSprintId(sprint.id);
    } catch {
      setCreateError("Couldn't create sprint window — verify dates and ticket keys.");
    }
  }

  const maxWeighted = burndown ? Math.max(1, ...burndown.points.map((p) => p.planned_tickets)) : 1;

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Iteration Health"
        icon={<Timer className="h-5 w-5" aria-hidden />}
        title="Sprints & Burndown"
        subtitle="Confidence-weighted completion history built from verified code evidence — never a self-reported percentage."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      <Card className="mt-8">
        <p className="mb-4 font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
          Start tracking a sprint window
        </p>
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <label className="block text-xs font-semibold text-[var(--text-dim)]">Sprint name</label>
            <Input aria-label="Sprint name" className="mt-1.5" value={name} onChange={(e) => setName(e.target.value)} placeholder="Sprint 12" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[var(--text-dim)]">Start</label>
            <Input aria-label="Start" type="date" className="mt-1.5" value={start} onChange={(e) => setStart(e.target.value)} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[var(--text-dim)]">End</label>
            <Input aria-label="End" type="date" className="mt-1.5" value={end} onChange={(e) => setEnd(e.target.value)} />
          </div>
          <div className="min-w-[200px] flex-1">
            <label className="block text-xs font-semibold text-[var(--text-dim)]">Planned ticket keys (comma-separated)</label>
            <Input aria-label="Planned ticket keys (comma-separated)" className="mt-1.5 w-full" value={ticketKeys} onChange={(e) => setTicketKeys(e.target.value)} placeholder="ENG-1, ENG-2" />
          </div>
          <PrimaryButton onClick={handleCreate} disabled={!repoId || !name.trim()}>
            <Plus className="h-4 w-4" aria-hidden />
            Create sprint
          </PrimaryButton>
        </div>
        {createError && (
          <div className="mt-4">
            <ErrorState title="Create sprint failed" message={createError} />
          </div>
        )}
      </Card>

      {sprintsLoading && (
        <div className="mt-6">
          <PanelGridSkeleton count={1} />
        </div>
      )}

      {!sprintsLoading && sprintsError && (
        <div className="mt-6">
          <ErrorState title="Couldn't load sprints" message={sprintsError} onRetry={refreshSprints} />
        </div>
      )}

      {sprints.length > 0 && (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
          <Select aria-label="Select sprint" value={selectedSprintId ?? ""} onChange={(e) => setSelectedSprintId(e.target.value)}>
            {sprints.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
          <span className="font-mono text-xs text-[var(--text-dim)]">{sprints.length} sprint(s) indexed</span>
        </div>
      )}

      {burndownLoading && !burndown && (
        <Card className="mt-6 space-y-4">
          <SkeletonBox className="h-4 w-72" />
          <SkeletonBox className="h-44 w-full rounded-xl" />
          <SkeletonBox className="h-3 w-3/4" />
        </Card>
      )}

      {!burndownLoading && burndownError && selectedSprintId && (
        <div className="mt-6">
          <ErrorState title="Couldn't load burndown" message={burndownError} onRetry={() => refreshBurndown(selectedSprintId)} />
        </div>
      )}

      {burndown && !burndownError && (
        <FadeIn>
          <Card className="mt-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold text-[var(--foreground)]">{burndown.sprint.name}</h2>
                <p className="text-xs text-[var(--text-muted)]">Confidence-weighted completion across {burndown.points.length} observed day(s)</p>
              </div>
              <div className="flex items-center gap-4 text-xs text-[var(--text-muted)]">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-[#014251]" aria-hidden />
                  Verified complete
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-[#e7e9f0]" aria-hidden />
                  Remaining scope
                </span>
              </div>
            </div>

            <div className="mt-6 rounded-2xl border border-[var(--line)] bg-[#fafbfd] p-4">
              <div className="relative flex items-end gap-2 pl-8" style={{ height: 185 }}>
                <div className="pointer-events-none absolute inset-y-4 left-0 flex flex-col justify-between font-mono text-[10px] text-[var(--text-dim)]">
                  <span>{maxWeighted}</span>
                  <span>{Math.round(maxWeighted / 2)}</span>
                  <span>0</span>
                </div>
                <div className="pointer-events-none absolute inset-x-8 top-4 border-t border-dashed border-[var(--line)]" />
                <div className="pointer-events-none absolute inset-x-8 top-1/2 border-t border-dashed border-[var(--line)]" />
                {burndown.points.map((p) => {
                  const completePx = maxWeighted ? (p.confidence_weighted_complete / maxWeighted) * 140 : 0;
                  const remainPx = maxWeighted ? Math.max(0, (p.planned_tickets - p.confidence_weighted_complete) / maxWeighted) * 140 : 0;
                  return (
                    <div
                      key={p.day}
                      className="group relative z-10 flex flex-1 flex-col items-center justify-end gap-1"
                      title={`${new Date(p.day).toLocaleDateString()}: ${p.confidence_weighted_complete}/${p.planned_tickets}`}
                    >
                      <span className="pointer-events-none mb-0.5 hidden rounded-md bg-[#111318] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-white group-hover:block">
                        {p.confidence_weighted_complete.toFixed(1)}/{p.planned_tickets}
                      </span>
                      <div className="w-full max-w-[34px] overflow-hidden rounded-t-md bg-[#e7e9f0] transition-all">
                        <div className="w-full bg-[#e7e9f0]" style={{ height: `${remainPx}px` }} />
                        <div className="w-full bg-[#014251] transition-all duration-300 group-hover:bg-[#025b6f]" style={{ height: `${completePx}px` }} />
                      </div>
                      <span className="font-mono text-[10px] text-[var(--text-dim)]">
                        {new Date(p.day).toLocaleDateString(undefined, { month: "numeric", day: "numeric" })}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            <p className="mt-3 text-xs text-[var(--text-dim)]">
              Weighted complete = sum of ticket confidence (score/100) across planned keys. No synthetic interpolation for future days.
            </p>
          </Card>
        </FadeIn>
      )}

      <div className="mt-6 grid gap-6 md:grid-cols-2">
        {selectedSprintId && forecastEnabled && (
          <Card>
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-[#014251]" aria-hidden />
                <h2 className="text-sm font-semibold text-[var(--foreground)]">Delivery forecast</h2>
              </div>
              <SecondaryButton onClick={handleForecast} disabled={forecastStatus === "loading"} className="px-3.5 py-1.5 text-xs">
                <RefreshCw className="h-3.5 w-3.5" aria-hidden />
                {forecastStatus === "loading" ? "Projecting…" : forecast ? "Refresh" : "Project completion"}
              </SecondaryButton>
            </div>
            {forecastStatus === "error" && (
              <div className="mt-4">
                <ErrorState title="Projection failed" message="Couldn't reach the API to project this sprint." onRetry={handleForecast} />
              </div>
            )}
            {forecastStatus === "loading" && (
              <div className="mt-4 space-y-2">
                <SkeletonBox className="h-4 w-2/3" />
                <SkeletonBox className="h-4 w-1/2" />
              </div>
            )}
            {forecast && (
              <div className="mt-4 space-y-3 text-sm text-[var(--text-muted)]">
                <div className="flex items-baseline justify-between">
                  <span>Confidence-weighted done</span>
                  <span className="font-mono font-semibold text-[var(--foreground)]">
                    {forecast.current_confidence_weighted_complete.toFixed(1)} / {forecast.planned_tickets}
                  </span>
                </div>
                <MetricBar value={forecast.current_confidence_weighted_complete} max={Math.max(1, forecast.planned_tickets)} />
                {forecast.velocity_per_day !== null && (
                  <p className="text-xs text-[var(--text-dim)]">Observed pace: {forecast.velocity_per_day}/day</p>
                )}
                {forecast.projected_completion_date ? (
                  <Badge tone="brand">
                    Projected completion: {new Date(forecast.projected_completion_date).toLocaleDateString()}
                  </Badge>
                ) : (
                  forecast.projection_note && <p className="text-xs text-[var(--text-dim)]">{forecast.projection_note}</p>
                )}
                <p className="text-xs text-[var(--text-dim)]">{forecast.method}</p>
              </div>
            )}
          </Card>
        )}

        {selectedSprintId && accuracyEnabled && (
          <Card>
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-[var(--foreground)]">Planning &amp; Capacity Accuracy</h2>
              <SecondaryButton onClick={handleAccuracy} disabled={accuracyStatus === "loading"} className="px-3.5 py-1.5 text-xs">
                <RefreshCw className="h-3.5 w-3.5" aria-hidden />
                {accuracyStatus === "loading" ? "Computing…" : accuracy ? "Refresh" : "Compute"}
              </SecondaryButton>
            </div>
            {accuracyStatus === "error" && (
              <div className="mt-4">
                <ErrorState title="Accuracy calculation failed" message="Couldn't reach the API to compute accuracy for this sprint." onRetry={handleAccuracy} />
              </div>
            )}
            {accuracyStatus === "loading" && (
              <div className="mt-4 space-y-2">
                <SkeletonBox className="h-4 w-2/3" />
                <SkeletonBox className="h-4 w-1/2" />
              </div>
            )}
            {accuracy && (
              <div className="mt-4 space-y-3">
                <div className="space-y-1.5">
                  <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                    Delivery Risk Quadrant
                  </p>
                  <DeliveryRiskMatrix activeQuadrant={accuracy.risk_quadrant} />
                </div>
                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs">
                    <span className="text-[var(--text-dim)]">Planning accuracy</span>
                    <span className="font-mono font-semibold text-[var(--foreground)]">
                      {accuracy.planning_accuracy.value ?? "—"}% {accuracy.planning_accuracy.band && `(${accuracy.planning_accuracy.band.replace("_", " ")})`}
                    </span>
                  </div>
                  {accuracy.planning_accuracy.value !== null && <MetricBar value={accuracy.planning_accuracy.value} />}
                </div>
                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs">
                    <span className="text-[var(--text-dim)]">Capacity accuracy</span>
                    <span className="font-mono font-semibold text-[var(--foreground)]">
                      {accuracy.capacity_accuracy.value ?? "—"}% {accuracy.capacity_accuracy.band && `(${accuracy.capacity_accuracy.band.replace("_", " ")})`}
                    </span>
                  </div>
                  {accuracy.capacity_accuracy.value !== null && <MetricBar value={accuracy.capacity_accuracy.value} tone="success" />}
                </div>
                <p className="text-xs text-[var(--text-muted)]">
                  {accuracy.planned_completed_count} of {accuracy.planned_ticket_count} planned done, plus{" "}
                  {accuracy.added_completed_count} unplanned ({accuracy.total_completed_count} total).
                </p>
                <p className="text-xs text-[var(--text-dim)]">{accuracy.method_note}</p>
              </div>
            )}
          </Card>
        )}
      </div>

      {!repoId && !sprintsLoading && !sprintsError && (
        <div className="mt-6">
          <ConnectRepoPrompt context="sprint velocity and burndown charts" />
        </div>
      )}

      {!sprintsLoading && !sprintsError && sprints.length === 0 && repoId && (
        <div className="mt-6">
          <EmptyState
            icon={<Timer className="h-5 w-5" aria-hidden />}
            title="No sprints tracked yet"
            body="Create a sprint window above to monitor confidence-weighted burndown."
          />
        </div>
      )}
    </PageContainer>
  );
}
