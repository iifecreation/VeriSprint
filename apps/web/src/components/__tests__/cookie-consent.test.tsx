import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { CookieConsent, CookiePreferencesButton } from "../CookieConsent";
import {
  CONSENT_COOKIE_NAME,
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

describe("web CookieConsent & preference lifecycle", () => {
  it("renders consent banner without pre-enabling optional categories", () => {
    render(<CookieConsent />);

    expect(screen.getByRole("region", { name: "Cookie consent" })).toBeInTheDocument();
    expect(hasConsent("essential")).toBe(true);
    expect(hasConsent("preferences")).toBe(false);
    expect(hasConsent("analytics")).toBe(false);
    expect(document.cookie).not.toContain(CONSENT_COOKIE_NAME);
  });

  it("persists rejection and allows reopening and changing consent via sidebar button", () => {
    render(
      <>
        <CookiePreferencesButton />
        <CookieConsent />
      </>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Reject non-essential" }));
    expect(readConsent()).toMatchObject({ essential: true, preferences: false, analytics: false });

    fireEvent.click(screen.getByRole("button", { name: "Cookie preferences" }));
    expect(screen.getByRole("heading", { name: /cookie & privacy preferences/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Accept all" }));
    expect(hasConsent("preferences")).toBe(true);
    expect(hasConsent("analytics")).toBe(true);
  });

  it("clears non-essential preference storage when preferences are declined", () => {
    document.cookie = "verisprint_pref_ui=compact; Path=/";
    window.localStorage.setItem("verisprint_pref_repo", "repo-1");

    render(<CookieConsent />);

    act(() => {
      openCookiePreferences();
    });
    fireEvent.click(screen.getByRole("button", { name: "Reject non-essential" }));

    expect(hasConsent("preferences")).toBe(false);
    expect(document.cookie).not.toContain("verisprint_pref_ui=");
    expect(window.localStorage.getItem("verisprint_pref_repo")).toBeNull();
  });
});
