"use client";

import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { ShieldCheck, SlidersHorizontal, X } from "lucide-react";
import {
  OPEN_PREFERENCES_EVENT,
  isGlobalPrivacyControlEnabled,
  openCookiePreferences,
  readConsent,
  useConsent,
} from "@/lib/consent";

export function CookiePreferencesButton({ className = "" }: { className?: string }) {
  return (
    <button
      type="button"
      onClick={openCookiePreferences}
      className={className || "transition-colors hover:text-white cursor-pointer"}
    >
      Cookie preferences
    </button>
  );
}

export function CookieConsent() {
  const { consent, hydrated, save, acceptAll, rejectNonEssential } = useConsent();
  const [modalOpen, setModalOpen] = useState(false);
  const [prefsEnabled, setPrefsEnabled] = useState(false);
  const [analyticsEnabled, setAnalyticsEnabled] = useState(false);
  const gpcDetected = useSyncExternalStore(
    () => () => {},
    isGlobalPrivacyControlEnabled,
    () => false,
  );

  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const headingId = useId();
  const prefSwitchId = useId();
  const analyticsSwitchId = useId();

  function openModal() {
    setPrefsEnabled(consent?.preferences ?? false);
    setAnalyticsEnabled(consent?.analytics ?? false);
    setModalOpen(true);
  }

  useEffect(() => {
    const onOpen = () => {
      const current = readConsent();
      setPrefsEnabled(current?.preferences ?? false);
      setAnalyticsEnabled(current?.analytics ?? false);
      setModalOpen(true);
    };
    window.addEventListener(OPEN_PREFERENCES_EVENT, onOpen);
    return () => window.removeEventListener(OPEN_PREFERENCES_EVENT, onOpen);
  }, []);

  // Sync native <dialog> top-layer modal open/close & Safari closedby="any" light-dismiss fallback
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (modalOpen && !dialog.open) {
      if (typeof dialog.showModal === "function") {
        dialog.showModal();
      } else {
        dialog.setAttribute("open", "");
      }
    } else if (!modalOpen && dialog.open) {
      if (typeof dialog.close === "function") {
        dialog.close();
      } else {
        dialog.removeAttribute("open");
      }
    }
  }, [modalOpen]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if ("closedBy" in HTMLDialogElement.prototype) return;

    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) {
        dialog.close();
      }
    };
    dialog.addEventListener("pointerdown", onDown);
    dialog.addEventListener("pointerup", onUp);
    return () => {
      dialog.removeEventListener("pointerdown", onDown);
      dialog.removeEventListener("pointerup", onUp);
    };
  }, []);

  function handleDialogClose() {
    const dialog = dialogRef.current;
    if (dialog) dialog.returnValue = "";
    setModalOpen(false);
  }

  function handleSavePreferences() {
    save({ preferences: prefsEnabled, analytics: analyticsEnabled }, "preferences");
    setModalOpen(false);
  }

  function handleModalAcceptAll() {
    acceptAll();
    setModalOpen(false);
  }

  function handleModalRejectAll() {
    rejectNonEssential();
    setModalOpen(false);
  }

  const showBanner = hydrated && consent === null && !modalOpen;

  return (
    <>
      {showBanner && (
        <section
          aria-label="Cookie consent"
          className="fixed inset-x-0 bottom-0 z-[90] p-4 sm:bottom-5 sm:left-auto sm:right-5 sm:max-w-lg sm:p-0"
        >
          <div className="rounded-2xl border border-[#d5d9e6] bg-white/96 p-5 shadow-[0_20px_50px_-12px_rgba(17,24,39,0.22)] backdrop-blur-md">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-[#e7e9f0] bg-[#fafafc] text-[#014251]">
                  <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                </div>
                <h2 className="text-sm font-bold text-[#111111]">Your privacy &amp; cookies</h2>
              </div>
              {gpcDetected && (
                <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-800">
                  GPC active
                </span>
              )}
            </div>

            <p className="mt-2.5 text-xs leading-relaxed text-[#52576b]">
              VeriSprint uses strictly necessary cookies to secure authentication and remember your consent choice. We
              set zero advertising trackers and keep optional diagnostics off unless you opt in.{" "}
              <Link href="/privacy#cookies" className="font-semibold text-[#014251] underline underline-offset-2">
                Cookie details
              </Link>
              .
            </p>

            <div className="mt-4 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={rejectNonEssential}
                className="flex-1 rounded-full border border-[#d5d9e6] bg-white px-4 py-2 text-xs font-semibold text-[#111111] transition-colors hover:bg-[#f4f5f9] cursor-pointer"
              >
                Reject non-essential
              </button>
              <button
                type="button"
                onClick={acceptAll}
                className="flex-1 rounded-full bg-[#014251] px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-[#025b6f] cursor-pointer"
              >
                Accept all
              </button>
              <button
                type="button"
                onClick={openModal}
                className="inline-flex items-center justify-center gap-1.5 rounded-full border border-transparent px-3 py-2 text-xs font-semibold text-[#52576b] transition-colors hover:bg-[#f4f5f9] hover:text-[#111111] cursor-pointer"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Preferences</span>
              </button>
            </div>
          </div>
        </section>
      )}

      {/* Native top-layer modal dialog (browser manages focus, Esc, backdrop, inertness) */}
      <dialog
        ref={dialogRef}
        aria-labelledby={headingId}
        onClose={handleDialogClose}
        {...({ closedby: "any" } as Record<string, string>)}
        className="m-auto w-[min(92vw,34rem)] rounded-2xl border border-[#d5d9e6] bg-white p-0 text-[#111111] shadow-[0_24px_70px_-16px_rgba(17,24,39,0.3)]"
      >
        <div className="p-6">
          <div className="flex items-start justify-between gap-4 border-b border-[#e7e9f0] pb-4">
            <div>
              <h1 id={headingId} className="text-base font-bold text-[#111111]">
                Cookie &amp; privacy preferences
              </h1>
              <p className="mt-1 text-xs text-[#52576b]">
                Manage which optional categories VeriSprint may store in this browser. You can change or withdraw
                consent at any time.
              </p>
            </div>
            <button
              type="button"
              autoFocus
              onClick={() => dialogRef.current?.close()}
              aria-label="Close cookie preferences"
              className="rounded-lg p-1.5 text-[#6f7589] transition-colors hover:bg-[#f4f5f9] hover:text-[#111111] cursor-pointer"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          {gpcDetected && (
            <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-900">
              Global Privacy Control (GPC) signal detected — optional cookies remain disabled unless explicitly enabled
              below.
            </div>
          )}

          <div className="mt-5 space-y-3">
            {/* Strictly necessary */}
            <div className="rounded-xl border border-[#e7e9f0] bg-[#fafafc] p-4">
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-semibold text-[#111111]">Strictly necessary</p>
                <span className="rounded-full border border-[#cde0e4] bg-[#eef5f6] px-2.5 py-0.5 font-mono text-[10px] font-semibold text-[#014251]">
                  Always active
                </span>
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-[#52576b]">
                Required for session security (<code className="font-mono text-[11px]">verisprint_refresh</code> HttpOnly cookie), CSRF protection, and storing your
                consent record (<code className="font-mono text-[11px]">verisprint_consent</code>).
              </p>
            </div>

            {/* Preferences */}
            <label
              htmlFor={prefSwitchId}
              className="flex cursor-pointer items-start justify-between gap-4 rounded-xl border border-[#e7e9f0] bg-white p-4 transition-colors hover:border-[#d5d9e6]"
            >
              <div>
                <p className="text-sm font-semibold text-[#111111]">Preferences &amp; workspace state</p>
                <p className="mt-1 text-xs leading-relaxed text-[#52576b]">
                  Remembers non-essential UI ergonomics such as last selected repository filters and view modes.
                </p>
              </div>
              <input
                id={prefSwitchId}
                type="checkbox"
                checked={prefsEnabled}
                onChange={(e) => setPrefsEnabled(e.target.checked)}
                {...({ switch: "" } as Record<string, string>)}
                className="mt-1 h-4 w-7 shrink-0 cursor-pointer accent-[#014251]"
              />
            </label>

            {/* Diagnostics & analytics */}
            <label
              htmlFor={analyticsSwitchId}
              className="flex cursor-pointer items-start justify-between gap-4 rounded-xl border border-[#e7e9f0] bg-white p-4 transition-colors hover:border-[#d5d9e6]"
            >
              <div>
                <p className="text-sm font-semibold text-[#111111]">Diagnostics &amp; product analytics</p>
                <p className="mt-1 text-xs leading-relaxed text-[#52576b]">
                  Helps measure aggregate page reliability and onboarding friction without cross-site ad tracking. Off
                  by default.
                </p>
              </div>
              <input
                id={analyticsSwitchId}
                type="checkbox"
                checked={analyticsEnabled}
                onChange={(e) => setAnalyticsEnabled(e.target.checked)}
                {...({ switch: "" } as Record<string, string>)}
                className="mt-1 h-4 w-7 shrink-0 cursor-pointer accent-[#014251]"
              />
            </label>
          </div>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-2 border-t border-[#e7e9f0] pt-4">
            <button
              type="button"
              onClick={handleModalRejectAll}
              className="rounded-full border border-[#d5d9e6] bg-white px-4 py-2 text-xs font-semibold text-[#111111] transition-colors hover:bg-[#f4f5f9] cursor-pointer"
            >
              Reject non-essential
            </button>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleSavePreferences}
                className="rounded-full border border-[#014251]/30 bg-[#eef5f6] px-4 py-2 text-xs font-semibold text-[#014251] transition-colors hover:bg-[#dcecef] cursor-pointer"
              >
                Save preferences
              </button>
              <button
                type="button"
                onClick={handleModalAcceptAll}
                className="rounded-full bg-[#014251] px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-[#025b6f] cursor-pointer"
              >
                Accept all
              </button>
            </div>
          </div>
        </div>
      </dialog>
    </>
  );
}
