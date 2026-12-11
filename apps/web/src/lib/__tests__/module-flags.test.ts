import { beforeEach, describe, expect, it, vi } from "vitest";

const resolved = vi.fn();
vi.mock("@/lib/api", () => ({ api: { resolvedFeatureFlags: (keys: string[]) => resolved(keys) } }));
let token = "t1";
vi.mock("@/lib/auth", () => ({ getAccessToken: () => token }));

describe("module flags", () => {
  beforeEach(() => {
    vi.resetModules();
    resolved.mockReset();
    token = "t1";
  });

  it("shows ungated links always and flagged links only when a flag is on", async () => {
    const { isNavLinkVisible } = await import("@/lib/moduleFlags");
    expect(isNavLinkVisible("/dashboard", null)).toBe(true);
    expect(isNavLinkVisible("/standup", null)).toBe(false); // still loading → hidden
    expect(isNavLinkVisible("/standup", { standups: false })).toBe(false);
    expect(isNavLinkVisible("/standup", { standups: true })).toBe(true);
    expect(isNavLinkVisible("/insights", { dora_panel: false, risk_radar: true })).toBe(true);
  });

  it("asks the server once per session token, for every nav flag in one call", async () => {
    resolved.mockResolvedValue({ flags: { standups: true } });
    const { loadModuleFlags, NAV_FLAGS } = await import("@/lib/moduleFlags");
    await loadModuleFlags();
    await loadModuleFlags();
    expect(resolved).toHaveBeenCalledTimes(1);
    const keys = resolved.mock.calls[0][0] as string[];
    for (const k of Object.values(NAV_FLAGS).flat()) expect(keys).toContain(k);
    token = "t2"; // another sign-in, maybe another workspace
    await loadModuleFlags();
    expect(resolved).toHaveBeenCalledTimes(2);
  });

  it("retries after a failed lookup instead of caching the failure", async () => {
    resolved.mockRejectedValueOnce(new Error("offline")).mockResolvedValue({ flags: {} });
    const { loadModuleFlags } = await import("@/lib/moduleFlags");
    await expect(loadModuleFlags()).rejects.toThrow("offline");
    await expect(loadModuleFlags()).resolves.toEqual({});
  });
});
