import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  bootstrapSession,
  clearTokens,
  decodeAccessTokenClaims,
  getAccessToken,
  isLoggedIn,
  logout,
  refreshAccessToken,
  setAccessToken,
} from "../auth";
import { api } from "../api";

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

describe("admin in-memory token storage", () => {
  it("keeps the access token in memory only — no localStorage writes", () => {
    expect(isLoggedIn()).toBe(false);
    setAccessToken("admin-a1");
    expect(getAccessToken()).toBe("admin-a1");
    expect(isLoggedIn()).toBe(true);
    expect(setItemSpy).not.toHaveBeenCalled();
    expect(localStorage.getItem("verisprint_admin_access_token")).toBeNull();
    expect(localStorage.getItem("verisprint_admin_refresh_token")).toBeNull();
  });

  it("decodes valid JWT claims and ignores malformed tokens", () => {
    setAccessToken(fakeToken({ role: "admin", workspace_id: null, sub: "adm-1" }));
    expect(decodeAccessTokenClaims()).toEqual({ role: "admin", workspace_id: null, sub: "adm-1" });
    setAccessToken("bad");
    expect(decodeAccessTokenClaims()).toBeNull();
  });
});

describe("admin session bootstrap and refresh", () => {
  it("POSTs /admin/auth/session with credentials 'include'", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ access_token: "adm-new", expires_in: 900, admin: { id: "1" } }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const token = await bootstrapSession();
    expect(token).toBe("adm-new");
    expect(getAccessToken()).toBe("adm-new");
    expect(setItemSpy).not.toHaveBeenCalled();

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/admin\/auth\/session$/);
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
  });

  it("clears token on 401 refresh and calls /admin/auth/logout on logout", async () => {
    setAccessToken("adm-old");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 401 })));
    expect(await refreshAccessToken()).toBeNull();
    expect(getAccessToken()).toBeNull();

    setAccessToken("adm-2");
    const logoutFetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", logoutFetch);
    await logout();
    expect(getAccessToken()).toBeNull();
    expect(logoutFetch.mock.calls[0][0]).toMatch(/\/admin\/auth\/logout$/);
    expect(logoutFetch.mock.calls[0][1].credentials).toBe("include");
  });

  it("calls admin webhook list/replay and workspace erasure endpoints with credentials", async () => {
    setAccessToken("adm-tok");
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: "wh-1", provider: "stripe", status: "processed" }), { status: 200 }),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify({ erased: true, workspace_id: "ws-1" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await api.adminListWebhooks("failed");
    await api.adminReplayWebhook("wh-1");
    await api.adminEraseWorkspace("ws-1", "acme", "pw", "123456");

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/admin\/webhooks\?status=failed$/);
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/admin\/webhooks\/wh-1\/replay$/);
    expect(fetchMock.mock.calls[1][1].method).toBe("POST");
    expect(fetchMock.mock.calls[2][0]).toMatch(/\/admin\/workspaces\/ws-1\/erase$/);
    expect(fetchMock.mock.calls[2][1].method).toBe("POST");
    expect(JSON.parse(fetchMock.mock.calls[2][1].body)).toEqual({ confirm_account_login: "acme", password: "pw", mfa_code: "123456" });
  });
});
