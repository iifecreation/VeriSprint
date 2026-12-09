"use client";

import { useEffect, useMemo, useState } from "react";
import { api, type AdminFeatureFlag } from "@/lib/api";
import { AdminPageHeader, ServerConnectionAlert } from "@/components/AdminShell";
import { EmptyState, ListSkeleton } from "@/components/Skeletons";
import { Card, Badge, Input, PrimaryButton, Select, GhostButton } from "@/components/ui";
import {
  Plus,
  ToggleLeft,
  ToggleRight,
  RefreshCw,
  Search,
  Sparkles,
} from "lucide-react";

const CORE_SEI_FLAG_KEYS = new Set([
  "dora_panel",
  "git_efficiency_metrics",
  "investment_profile",
  "code_health_signals",
  "risk_radar",
  "team_goals",
  "code_provenance",
  "blocker_nudge_bot",
]);

export default function FeatureFlagsControlPage() {
  const [flags, setFlags] = useState<AdminFeatureFlag[]>([]);
  const [newKey, setNewKey] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newTier, setNewTier] = useState<string>("");
  const [newGlobal, setNewGlobal] = useState(false);
  const [creating, setCreating] = useState(false);
  const [loading, setLoading] = useState(true);
  const [enablingSei, setEnablingSei] = useState(false);
  const [filterMode, setFilterMode] = useState<"all" | "global" | "restricted">("all");
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    api.adminListFlags()
      .then(setFlags)
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load feature flags from server");
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    queueMicrotask(() => load());
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!newKey.trim()) return;

    setCreating(true);
    setActionError(null);
    try {
      await api.adminCreateFlag({
        key: newKey.trim(),
        description: newDesc.trim() || undefined,
        enabled_globally: newGlobal,
        min_plan_tier: newTier || null,
      });
      setNewKey("");
      setNewDesc("");
      setNewTier("");
      setNewGlobal(false);
      load();
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to create feature flag.");
    } finally {
      setCreating(false);
    }
  }

  async function toggleGlobal(flag: AdminFeatureFlag) {
    setActionError(null);
    try {
      await api.adminUpdateFlag(flag.id, {
        enabled_globally: !flag.enabled_globally,
      });
      load();
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to toggle feature flag.");
    }
  }

  async function updateMinTier(flag: AdminFeatureFlag, tier: string) {
    setActionError(null);
    try {
      await api.adminUpdateFlag(flag.id, {
        min_plan_tier: tier || null,
      });
      load();
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to update minimum tier.");
    }
  }

  const disabledCoreSeiFlags = useMemo(
    () => flags.filter((f) => CORE_SEI_FLAG_KEYS.has(f.key) && !f.enabled_globally),
    [flags],
  );

  async function enableCoreSeiPack() {
    if (disabledCoreSeiFlags.length === 0) return;
    setEnablingSei(true);
    setActionError(null);
    try {
      await Promise.all(
        disabledCoreSeiFlags.map((flag) => api.adminUpdateFlag(flag.id, { enabled_globally: true })),
      );
      load();
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to enable core SEI flags.");
    } finally {
      setEnablingSei(false);
    }
  }

  const filteredFlags = useMemo(() => {
    const q = query.trim().toLowerCase();
    return flags.filter((flag) => {
      if (filterMode === "global" && !flag.enabled_globally) return false;
      if (filterMode === "restricted" && flag.enabled_globally) return false;
      if (!q) return true;
      return flag.key.toLowerCase().includes(q) || (flag.description ?? "").toLowerCase().includes(q);
    });
  }, [flags, filterMode, query]);

  return (
    <div className="space-y-8">
      <AdminPageHeader
        title="Feature Flags & Killswitches"
        description="Cross-tenant feature switches, beta rollouts, and runtime killswitch controls evaluated per-request."
        actions={
          <div className="flex flex-wrap items-center gap-3">
            {disabledCoreSeiFlags.length > 0 && (
              <GhostButton
                onClick={enableCoreSeiPack}
                disabled={enablingSei || loading}
                className="border-brand/25 bg-brand/5 text-brand hover:bg-brand/10 text-xs"
              >
                <Sparkles className="h-3.5 w-3.5" />
                <span>{enablingSei ? "Enabling SEI Pack…" : `Enable SEI Pack (${disabledCoreSeiFlags.length})`}</span>
              </GhostButton>
            )}
            <span className="text-xs font-mono text-[var(--text-dim)]">Total: {flags.length} flags</span>
            <button
              onClick={load}
              disabled={loading}
              className="p-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] text-xs text-[var(--text-muted)] hover:text-[var(--foreground)] transition-colors"
              title="Refresh feature flags"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin text-brand" : ""}`} />
            </button>
          </div>
        }
      />

      {error && <ServerConnectionAlert error={error} onRetry={load} />}

      {/* Flag Creator Form */}
      <Card className="p-6">
        <h3 className="font-bold text-sm text-[var(--foreground)] mb-4 flex items-center gap-2">
          <Plus className="h-4 w-4 text-brand" />
          <span>Provision New Feature Flag</span>
        </h3>
        <form onSubmit={handleCreate} className="grid grid-cols-1 gap-4 sm:grid-cols-4 items-end">
          <div className="sm:col-span-1">
            <label className="block text-xs font-mono uppercase tracking-wider text-[var(--text-dim)] mb-1">
              Flag Key
            </label>
            <Input
              type="text"
              required
              placeholder="e.g. beta_mcp_chat"
              value={newKey}
              onChange={(e) => setNewKey(e.target.value)}
              className="w-full font-mono text-xs"
            />
          </div>

          <div className="sm:col-span-1">
            <label className="block text-xs font-mono uppercase tracking-wider text-[var(--text-dim)] mb-1">
              Description
            </label>
            <Input
              type="text"
              placeholder="Controls access to..."
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              className="w-full text-xs"
            />
          </div>

          <div className="sm:col-span-1">
            <label className="block text-xs font-mono uppercase tracking-wider text-[var(--text-dim)] mb-1">
              Minimum Plan Tier
            </label>
            <Select
              value={newTier}
              onChange={(e) => setNewTier(e.target.value)}
              className="w-full text-xs"
            >
              <option value="">No Minimum (Free+)</option>
              <option value="team">Team+</option>
              <option value="growth">Growth+</option>
              <option value="agency">Agency+</option>
              <option value="enterprise">Enterprise Only</option>
            </Select>
          </div>

          <div className="sm:col-span-1 flex items-center gap-3">
            <label className="flex items-center gap-2 text-xs font-mono cursor-pointer select-none">
              <input
                type="checkbox"
                checked={newGlobal}
                onChange={(e) => setNewGlobal(e.target.checked)}
                className="rounded border-[var(--line)] bg-[var(--surface)] text-brand"
              />
              <span>Enabled Globally</span>
            </label>
            <PrimaryButton type="submit" disabled={creating} className="text-xs py-2 px-4 ml-auto">
              {creating ? "Adding…" : "Add Flag"}
            </PrimaryButton>
          </div>
        </form>
      </Card>

      {/* Flag List */}
      <div className="space-y-4">
        {flags.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface)] p-1">
              {(["all", "global", "restricted"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setFilterMode(mode)}
                  className={`rounded-full px-3 py-1 text-xs font-semibold capitalize transition-colors ${
                    filterMode === mode
                      ? "bg-[#014251] text-white"
                      : "text-[var(--text-muted)] hover:text-[var(--foreground)]"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
            <div className="relative min-w-[220px] flex-1 sm:max-w-xs">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-dim)]" />
              <Input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter flags by key…"
                className="w-full pl-8 text-xs"
              />
            </div>
          </div>
        )}
        {actionError && <ServerConnectionAlert error={actionError} />}
        {loading ? (
          <ListSkeleton count={4} />
        ) : filteredFlags.length === 0 ? (
          <EmptyState
            title={flags.length === 0 ? "No feature flags found in database" : "No matching feature flags"}
            body={flags.length === 0 ? "Create a global flag or tier restriction above." : "Clear your filter or search query."}
          />
        ) : (
          filteredFlags.map((flag, idx) => (
            <Card key={flag.id} className="animate-fade-in-up p-6" style={{ animationDelay: `${Math.min(idx, 8) * 35}ms` }}>
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex items-center gap-2.5">
                    <span className="font-mono font-bold text-sm text-[var(--foreground)]">{flag.key}</span>
                    <Badge variant={flag.enabled_globally ? "success" : "default"}>
                      {flag.enabled_globally ? "GLOBAL" : "RESTRICTED"}
                    </Badge>
                    {flag.min_plan_tier && (
                      <Badge variant="accent">{flag.min_plan_tier.toUpperCase()}+</Badge>
                    )}
                  </div>
                  {flag.description && (
                    <p className="text-xs text-[var(--text-dim)]">{flag.description}</p>
                  )}
                  <span className="font-mono text-[10px] text-[var(--text-dim)] block">
                    Updated: {new Date(flag.updated_at).toLocaleString([], { dateStyle: "short", timeStyle: "short" })}
                  </span>
                </div>

                <div className="flex items-center gap-4 shrink-0">
                  <Select
                    value={flag.min_plan_tier || ""}
                    onChange={(e) => updateMinTier(flag, e.target.value)}
                    className="text-xs font-mono"
                  >
                    <option value="">Any Tier</option>
                    <option value="team">Team+</option>
                    <option value="growth">Growth+</option>
                    <option value="agency">Agency+</option>
                    <option value="enterprise">Enterprise</option>
                  </Select>

                  <button
                    onClick={() => toggleGlobal(flag)}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-semibold transition-all ${
                      flag.enabled_globally
                        ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                        : "border-[var(--line)] bg-[var(--surface)] text-[var(--text-muted)] hover:text-[var(--foreground)]"
                    }`}
                  >
                    {flag.enabled_globally ? (
                      <>
                        <ToggleRight className="h-4 w-4" />
                        <span>Enabled</span>
                      </>
                    ) : (
                      <>
                        <ToggleLeft className="h-4 w-4" />
                        <span>Disabled</span>
                      </>
                    )}
                  </button>
                </div>
              </div>
            </Card>
          ))
        )}
      </div>
    </div>
  );
}
