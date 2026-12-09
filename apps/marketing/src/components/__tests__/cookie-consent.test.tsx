import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { CookieConsent, CookiePreferencesButton } from "../CookieConsent";
import {
  CONSENT_COOKIE_NAME,
  CONSENT_STORAGE_KEY,
  __resetConsentCacheForTest,
  hasConsent,
  openCookiePreferences,
  readConsent,
} from "@/lib/consent";

function clearAllCookies() {
  for (const part of document.cookie.split(";")) {
    const eq = part.indexOf("=");
    const name = (eq > -1 ? part.slice(0, eq) : part).trim();
    if (name) {
      document.cookie = `${name}=; Path=/; Max-Age=0`;
    }
  }
}

beforeEach(() => {
  clearAllCookies();
  window.localStorage.clear();
  __resetConsentCacheForTest();

  Object.defineProperty(window.navigator, "globalPrivacyControl", {
    configurable: true,
    value: false,
  });

  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
});

afterEach(() => {
  cleanup();
  clearAllCookies();
  window.localStorage.clear();
  __resetConsentCacheForTest();
  vi.restoreAllMocks();
});

describe("marketing CookieConsent & consent lifecycle", () => {
  it("defaults optional consent to false and sets zero consent cookies before user action", () => {
    render(<CookieConsent />);

    expect(screen.getByRole("region", { name: "Cookie consent" })).toBeInTheDocument();
    expect(document.cookie).not.toContain(CONSENT_COOKIE_NAME);
    expect(hasConsent("essential")).toBe(true);
    expect(hasConsent("preferences")).toBe(false);
    expect(hasConsent("analytics")).toBe(false);
  });

  it("rejects non-essential cookies cleanly with equal primary button access", () => {
    render(<CookieConsent />);

    fireEvent.click(screen.getByRole("button", { name: "Reject non-essential" }));

    expect(screen.queryByRole("region", { name: "Cookie consent" })).not.toBeInTheDocument();
    const record = readConsent();
    expect(record).not.toBeNull();
    expect(record?.essential).toBe(true);
    expect(record?.preferences).toBe(false);
    expect(record?.analytics).toBe(false);
    expect(document.cookie).toContain(`${CONSENT_COOKIE_NAME}=`);
    expect(hasConsent("analytics")).toBe(false);
  });

  it("accepts all categories and cleans up optional analytics storage on later revocation", () => {
    render(
      <>
        <CookiePreferencesButton />
        <CookieConsent />
      </>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Accept all" }));
    expect(hasConsent("preferences")).toBe(true);
    expect(hasConsent("analytics")).toBe(true);

    // Simulate optional cookies/storage placed after consent
    document.cookie = "_ga=GA1.2.12345; Path=/";
    window.localStorage.setItem("verisprint_analytics_session", "abc");

    // Reopen preferences via trigger button and revoke analytics
    fireEvent.click(screen.getByRole("button", { name: "Cookie preferences" }));
    expect(screen.getByRole("heading", { name: /cookie & privacy preferences/i })).toBeInTheDocument();

    const checkboxes = screen.getAllByRole("checkbox");
    expect(checkboxes).toHaveLength(2);
    expect(checkboxes[0]).toBeChecked();
    expect(checkboxes[1]).toBeChecked();

    fireEvent.click(checkboxes[1]);
    fireEvent.click(screen.getByRole("button", { name: "Save preferences" }));

    expect(hasConsent("preferences")).toBe(true);
    expect(hasConsent("analytics")).toBe(false);
    expect(document.cookie).not.toContain("_ga=");
    expect(window.localStorage.getItem("verisprint_analytics_session")).toBeNull();
  });

  it("shows Global Privacy Control indicator when GPC is enabled and supports event-driven reopening", () => {
    Object.defineProperty(window.navigator, "globalPrivacyControl", {
      configurable: true,
      value: true,
    });

    render(<CookieConsent />);
    expect(screen.getByText("GPC active")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Reject non-essential" }));
    expect(screen.queryByRole("region", { name: "Cookie consent" })).not.toBeInTheDocument();

    act(() => {
      openCookiePreferences();
    });
    expect(screen.getByText(/Global Privacy Control \(GPC\) signal detected/i)).toBeInTheDocument();
    expect(window.localStorage.getItem(CONSENT_STORAGE_KEY)).toBeTruthy();
  });
});
