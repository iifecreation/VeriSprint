import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  bootstrapSession,
  canRecordMilestoneDecision,
  clearTokens,
  decodeAccessTokenClaims,
  getAccessToken,
  isLoggedIn,
  isReadOnlyRole,
  isWorkspaceAdminRole,
  logout,
  refreshAccessToken,
  setAccessToken,
} from "../auth";
import { api } from "../api";

/** A real base64url-encoded JWT-shaped string — same encoding
 * decodeAccessTokenClaims expects (header.payload.signature, payload is
 * base64url without padding, same as a real backend-issued token). */
function fakeToken(claims: Record<string, unknown>): string {
  const base64url = (obj: Record<string, unknown>) =>
    btoa(JSON.stringify(obj)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return `${base64url({ alg: "HS256" })}.${base64url(claims)}.fakesignature`;
}

let setItemSpy: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  clearTokens();
  localStorage.clear();
  setItemSpy = vi.spyOn(Storage.prototype, "setItem");
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("in-memory token storage", () => {
  it("keeps the access token in memory only — no localStorage writes", () => {
    expect(isLoggedIn()).toBe(false);
    setAccessToken("a1");
    expect(getAccessToken()).toBe("a1");
    expect(isLoggedIn()).toBe(true);
    expect(setItemSpy).not.toHaveBeenCalled();
    expect(localStorage.getItem("verisprint_access_token")).toBeNull();
    expect(localStorage.getItem("verisprint_refresh_token")).toBeNull();
  });

  it("clearTokens resets the in-memory token and flips isLoggedIn back to false", () => {
    setAccessToken("a1");
    clearTokens();
    expect(getAccessToken()).toBeNull();
    expect(isLoggedIn()).toBe(false);
  });
});

describe("decodeAccessTokenClaims", () => {
  it("returns null when there's no token in memory", () => {
    expect(decodeAccessTokenClaims()).toBeNull();
  });

  it("decodes a real base64url JWT payload", () => {
    const token = fakeToken({ sub: "user-1", role: "workspace_admin", workspace_id: "ws-1" });
    setAccessToken(token);
    expect(decodeAccessTokenClaims()).toEqual({ sub: "user-1", role: "workspace_admin", workspace_id: "ws-1" });
  });

  it("returns null for a malformed token instead of throwing", () => {
    setAccessToken("not-a-real-jwt");
    expect(decodeAccessTokenClaims()).toBeNull();
  });
});

describe("bootstrapSession", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it("POSTs /auth/session with credentials 'include' and no body", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      json: async () => ({ access_token: "s1", expires_in: 900, user: { id: "u-1" } }),
    });

    const result = await bootstrapSession();
    expect(result).toBe("s1");
    expect(getAccessToken()).toBe("s1");
    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, init] = (fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("http://localhost:8000/auth/session");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(init.body).toBeUndefined();
  });

  it("returns null on 401 (no valid refresh cookie) and stores nothing", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue({ ok: false, status: 401 });

    const result = await bootstrapSession();
    expect(result).toBeNull();
    expect(getAccessToken()).toBeNull();
    expect(setItemSpy).not.toHaveBeenCalled();
  });

  it("returns an already-held token without hitting the network", async () => {
    setAccessToken("held");
    const result = await bootstrapSession();
    expect(result).toBe("held");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("caches a failed bootstrap so mounting pages don't re-POST", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue({ ok: false });
    await bootstrapSession();
    await bootstrapSession();
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("cancels the cached failure on a fresh login", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue({ ok: false });
    await bootstrapSession();
    setAccessToken("fresh");
    const result = await bootstrapSession();
    expect(result).toBe("fresh");
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});

describe("refreshAccessToken", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it("stores and returns the new access token on success", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      json: async () => ({ access_token: "new-access", expires_in: 900, user: { id: "u-1" } }),
    });

    const result = await refreshAccessToken();
    expect(result).toBe("new-access");
    expect(getAccessToken()).toBe("new-access");
    // The refresh token never touches client storage — httpOnly cookie only.
    expect(setItemSpy).not.toHaveBeenCalled();
    const [, init] = (fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(init.credentials).toBe("include");
  });

  it("clears the in-memory token and returns null on a non-ok response", async () => {
    setAccessToken("old-access");
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue({ ok: false });

    const result = await refreshAccessToken();
    expect(result).toBeNull();
    expect(getAccessToken()).toBeNull();
  });

  it("returns null (without throwing) on a network error", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("network down"));

    await expect(refreshAccessToken()).resolves.toBeNull();
  });

  it("de-duplicates concurrent callers into a single fetch", async () => {
    let resolveFetch: (value: unknown) => void = () => {};
    (fetch as ReturnType<typeof vi.fn>).mockReturnValue(
      new Promise((resolve) => {
        resolveFetch = resolve;
      })
    );

    const call1 = refreshAccessToken();
    const call2 = refreshAccessToken();
    resolveFetch({ ok: true, json: async () => ({ access_token: "new-access", expires_in: 900, user: {} }) });

    const [result1, result2] = await Promise.all([call1, call2]);
    expect(result1).toBe("new-access");
    expect(result2).toBe("new-access");
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});

describe("logout", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it("clears the in-memory token client-side even if the logout request fails", async () => {
    setAccessToken("a1");
    (fetch as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("network down"));

    await logout();
    expect(getAccessToken()).toBeNull();
    expect(setItemSpy).not.toHaveBeenCalled();
  });

  it("POSTs /auth/logout with credentials 'include'", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue({ ok: true });

    await logout();
    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, init] = (fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("http://localhost:8000/auth/logout");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
  });
});

describe("new settings & ticket sync API helpers", () => {
  beforeEach(() => {
    setAccessToken("valid-tok");
    vi.stubGlobal("fetch", vi.fn());
  });

  it("POSTs /tickets/sync with repo_id, provider, and optional project_key", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      new Response(JSON.stringify({ provider: "linear", created: 2, updated: 1, total: 3 }), { status: 200 }),
    );
    const res = await api.syncTickets({ repo_id: "repo-1", provider: "linear", project_key: "ENG" });
    expect(res).toEqual({ provider: "linear", created: 2, updated: 1, total: 3 });
    const [url, init] = (fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("http://localhost:8000/tickets/sync");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ repo_id: "repo-1", provider: "linear", project_key: "ENG" });
  });

  it("posts the typed name and password to /settings/workspace/erase (R10)", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockImplementation(async () =>
      new Response(JSON.stringify({ erased: true, workspace_id: "ws-1" }), { status: 200 }),
    );
    const res = await api.eraseWorkspace("Acme", "pw");
    expect(res.erased).toBe(true);
    const [url, init] = (fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("http://localhost:8000/settings/workspace/erase");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ confirm_workspace_name: "Acme", password: "pw" });
    await api.eraseWorkspace("Acme", "");  // GitHub/SSO accounts send no password
    expect(JSON.parse((fetch as ReturnType<typeof vi.fn>).mock.calls[1][1].body).password).toBeNull();
  });
});

describe("2.0 role helpers", () => {
  it("treats owner as a workspace admin", () => {
    expect(isWorkspaceAdminRole("owner")).toBe(true);
    expect(isWorkspaceAdminRole("workspace_admin")).toBe(true);
    for (const r of ["manager", "developer", "reviewer", "viewer", "client", null, undefined]) {
      expect(isWorkspaceAdminRole(r)).toBe(false);
    }
  });

  it("lets only owner, admin and reviewer decide milestones", () => {
    expect(["owner", "workspace_admin", "reviewer"].every(canRecordMilestoneDecision)).toBe(true);
    expect(["manager", "developer", "viewer", "client"].some(canRecordMilestoneDecision)).toBe(false);
  });

  it("marks viewer as read-only", () => {
    expect(isReadOnlyRole("viewer")).toBe(true);
    expect(isReadOnlyRole("developer")).toBe(false);
  });
});
