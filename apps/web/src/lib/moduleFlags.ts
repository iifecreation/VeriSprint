"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { getAccessToken } from "@/lib/auth";

/**
 * VeriSprint 2.0 hides legacy modules behind server-side flags
 * (01_PRODUCT_REQUIREMENTS §2). A nav link listed here shows only when at
 * least one of its flags is on for the caller's workspace, so the nav never
 * offers a page whose API would answer 403. Links not listed are always shown.
 * The server stays the authority: hiding a link is not authorization.
 */
export const NAV_FLAGS: Record<string, string[]> = {
  "/reviewers": ["pr_autoroute"],
  "/multi-repo": ["multi_repo_view"],
  "/insights": [
    "dora_panel", "code_health_signals", "risk_radar", "team_goals", "git_efficiency_metrics", "investment_profile",
  ],
  "/analytics": [
    "value_stream_view", "cost_capitalization", "investment_allocation", "visual_changelog",
    "ai_contribution_tracker", "ai_tool_cost_tracking", "code_provenance",
  ],
  "/standup": ["standups"],
  "/team": ["pulse_surveys"],
  "/roi": ["roi_report"],
};

/** Flags a page checks itself, not tied to a nav link. */
export const PAGE_FLAGS = ["legacy_reports"];

const ALL_KEYS = [...new Set([...Object.values(NAV_FLAGS).flat(), ...PAGE_FLAGS])];

let cache: { token: string; promise: Promise<Record<string, boolean>> } | null = null;

/** One request per session token for every flag the nav cares about. */
export function loadModuleFlags(): Promise<Record<string, boolean>> {
  const token = getAccessToken() ?? "";
  if (!cache || cache.token !== token) {
    const promise = api.resolvedFeatureFlags(ALL_KEYS).then((r) => r.flags);
    // A failed lookup isn't cached, so the next navigation retries it.
    promise.catch(() => {
      if (cache?.promise === promise) cache = null;
    });
    cache = { token, promise };
  }
  return cache.promise;
}

/** `null` while loading (and after a failed lookup): treat flagged links as hidden. */
export function useModuleFlags(): Record<string, boolean> | null {
  const [flags, setFlags] = useState<Record<string, boolean> | null>(null);
  useEffect(() => {
    let cancelled = false;
    loadModuleFlags()
      .then((f) => {
        if (!cancelled) setFlags(f);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);
  return flags;
}

export function isNavLinkVisible(href: string, flags: Record<string, boolean> | null): boolean {
  const keys = NAV_FLAGS[href];
  if (!keys) return true;
  return !!flags && keys.some((k) => flags[k]);
}
