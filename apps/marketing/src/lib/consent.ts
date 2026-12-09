"use client";

import { useSyncExternalStore } from "react";

export const CONSENT_COOKIE_NAME = "verisprint_consent";
export const CONSENT_STORAGE_KEY = "verisprint_consent_v1";
export const CONSENT_VERSION = 1;
export const CONSENT_MAX_AGE_SECONDS = 180 * 24 * 60 * 60;

export const CONSENT_CHANGED_EVENT = "verisprint:consent-changed";
export const OPEN_PREFERENCES_EVENT = "verisprint:open-cookie-preferences";

export type ConsentCategory = "essential" | "preferences" | "analytics";

export type ConsentPreferences = {
  essential: true;
  preferences: boolean;
  analytics: boolean;
};

export type ConsentRecord = ConsentPreferences & {
  version: number;
  updatedAt: string;
  source: "banner" | "preferences" | "gpc";
};

const OPTIONAL_ANALYTICS_COOKIES = ["_ga", "_gid", "_gat", "verisprint_analytics"] as const;
const OPTIONAL_PREFERENCE_COOKIES = ["verisprint_pref_ui", "verisprint_pref_filter"] as const;

let cachedRaw: string | null | undefined;
let cachedParsed: ConsentRecord | null = null;

export function isGlobalPrivacyControlEnabled(): boolean {
  if (typeof navigator === "undefined") return false;
  return (navigator as Navigator & { globalPrivacyControl?: boolean }).globalPrivacyControl === true;
}

function parseConsentString(raw: string | null | undefined): ConsentRecord | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(decodeURIComponent(raw)) as Partial<ConsentRecord>;
    if (
      typeof parsed !== "object" ||
      parsed === null ||
      parsed.version !== CONSENT_VERSION ||
      typeof parsed.preferences !== "boolean" ||
      typeof parsed.analytics !== "boolean" ||
      typeof parsed.updatedAt !== "string"
    ) {
      return null;
    }
    return {
      version: CONSENT_VERSION,
      essential: true,
      preferences: parsed.preferences,
      analytics: parsed.analytics,
      updatedAt: parsed.updatedAt,
      source: parsed.source === "preferences" || parsed.source === "gpc" ? parsed.source : "banner",
    };
  } catch {
    return null;
  }
}

function readCookieValue(name: string): string | null {
  if (typeof document === "undefined") return null;
  const pairs = document.cookie ? document.cookie.split(";") : [];
  const prefix = `${name}=`;
  for (const part of pairs) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return trimmed.slice(prefix.length);
    }
  }
  return null;
}

function readRawConsent(): string | null {
  if (typeof window === "undefined") return null;
  const fromCookie = readCookieValue(CONSENT_COOKIE_NAME);
  if (fromCookie) return fromCookie;
  try {
    return window.localStorage.getItem(CONSENT_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function readConsent(): ConsentRecord | null {
  if (typeof window === "undefined") return null;
  const raw = readRawConsent();
  if (raw === cachedRaw) return cachedParsed;
  cachedRaw = raw;
  cachedParsed = parseConsentString(raw);
  return cachedParsed;
}

export function hasConsent(category: ConsentCategory): boolean {
  if (category === "essential") return true;
  const record = readConsent();
  if (!record) return false;
  return Boolean(record[category]);
}

function expireClientCookie(name: string): void {
  if (typeof document === "undefined") return;
  const secureAttr = typeof window !== "undefined" && window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${name}=; Path=/; Max-Age=0; SameSite=Lax${secureAttr}`;

  const cookieStore = (window as Window & { cookieStore?: { delete?: (name: string) => Promise<void> } }).cookieStore;
  if (cookieStore?.delete) {
    void cookieStore.delete(name).catch(() => {});
  }
}

function cleanupRevokedStorage(prefs: { preferences: boolean; analytics: boolean }): void {
  if (typeof window === "undefined") return;
  if (!prefs.analytics) {
    for (const cookieName of OPTIONAL_ANALYTICS_COOKIES) {
      expireClientCookie(cookieName);
    }
    try {
      for (let i = window.localStorage.length - 1; i >= 0; i--) {
        const key = window.localStorage.key(i);
        if (key && key.startsWith("verisprint_analytics_")) {
          window.localStorage.removeItem(key);
        }
      }
    } catch {
      // ignore storage errors in restricted contexts
    }
  }

  if (!prefs.preferences) {
    for (const cookieName of OPTIONAL_PREFERENCE_COOKIES) {
      expireClientCookie(cookieName);
    }
    try {
      for (let i = window.localStorage.length - 1; i >= 0; i--) {
        const key = window.localStorage.key(i);
        if (key && key.startsWith("verisprint_pref_")) {
          window.localStorage.removeItem(key);
        }
      }
    } catch {
      // ignore storage errors in restricted contexts
    }
  }
}

export function saveConsent(
  prefs: { preferences: boolean; analytics: boolean },
  source: ConsentRecord["source"] = "banner",
): ConsentRecord {
  const record: ConsentRecord = {
    version: CONSENT_VERSION,
    essential: true,
    preferences: prefs.preferences,
    analytics: prefs.analytics,
    updatedAt: new Date().toISOString(),
    source,
  };

  const serialized = JSON.stringify(record);
  const encoded = encodeURIComponent(serialized);

  if (typeof window !== "undefined") {
    const secureAttr = window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `${CONSENT_COOKIE_NAME}=${encoded}; Path=/; Max-Age=${CONSENT_MAX_AGE_SECONDS}; SameSite=Lax${secureAttr}`;

    const cookieStore = (
      window as Window & {
        cookieStore?: {
          set?: (init: { name: string; value: string; expires?: number; path?: string; sameSite?: "lax" | "strict" | "none" }) => Promise<void>;
        };
      }
    ).cookieStore;
    if (cookieStore?.set) {
      void cookieStore
        .set({
          name: CONSENT_COOKIE_NAME,
          value: encoded,
          path: "/",
          expires: Date.now() + CONSENT_MAX_AGE_SECONDS * 1000,
          sameSite: "lax",
        })
        .catch(() => {});
    }

    try {
      window.localStorage.setItem(CONSENT_STORAGE_KEY, serialized);
    } catch {
      // ignore storage errors in restricted contexts
    }

    cleanupRevokedStorage(prefs);

    cachedRaw = encoded;
    cachedParsed = record;
    window.dispatchEvent(new CustomEvent(CONSENT_CHANGED_EVENT, { detail: record }));
  }

  return record;
}

export function openCookiePreferences(): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent(OPEN_PREFERENCES_EVENT));
}

function subscribeConsent(callback: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const onChange = () => callback();
  window.addEventListener(CONSENT_CHANGED_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CONSENT_CHANGED_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

function getServerConsentSnapshot(): ConsentRecord | null {
  return null;
}

export function useConsent(): {
  consent: ConsentRecord | null;
  hydrated: boolean;
  save: (prefs: { preferences: boolean; analytics: boolean }, source?: ConsentRecord["source"]) => ConsentRecord;
  acceptAll: () => ConsentRecord;
  rejectNonEssential: () => ConsentRecord;
  openPreferences: () => void;
} {
  const hydrated = useSyncExternalStore(
    () => () => {},
    () => true,
    () => false,
  );
  const consent = useSyncExternalStore(subscribeConsent, readConsent, getServerConsentSnapshot);

  return {
    consent,
    hydrated,
    save: saveConsent,
    acceptAll: () => saveConsent({ preferences: true, analytics: true }, "banner"),
    rejectNonEssential: () => saveConsent({ preferences: false, analytics: false }, "banner"),
    openPreferences: openCookiePreferences,
  };
}

export function __resetConsentCacheForTest(): void {
  cachedRaw = undefined;
  cachedParsed = null;
}
