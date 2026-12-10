"use client";

import { useEffect, useState } from "react";
import { api, type CurrentAdmin, type MfaSetup } from "@/lib/api";
import { AdminPageHeader } from "@/components/AdminShell";
import { Badge, Card, GhostButton, Input, PrimaryButton } from "@/components/ui";
import { KeyRound, ShieldAlert, ShieldCheck } from "lucide-react";

/** The API's user-facing `detail` text from an apiFetch error, never the raw body. */
function detailOf(err: unknown, fallback: string): string {
  const message = err instanceof Error ? err.message : "";
  const match = message.match(/\{[\s\S]*\}$/);
  if (match) {
    try {
      const detail = (JSON.parse(match[0]) as { detail?: unknown }).detail;
      if (typeof detail === "string" && detail) return detail;
    } catch {
      // not JSON
    }
  }
  return fallback;
}

/** Operator MFA (R07): enroll an authenticator app, or turn it off where allowed. */
export default function AccountSecurityPage() {
  const [me, setMe] = useState<CurrentAdmin | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [setup, setSetup] = useState<MfaSetup | null>(null);
  const [code, setCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try {
      setMe(await api.me());
    } catch (err) {
      setLoadError(detailOf(err, "Couldn't load your account."));
    }
  }

  useEffect(() => {
    queueMicrotask(() => {
      refresh();
    });
  }, []);

  async function begin() {
    setBusy(true);
    setError(null);
    try {
      setSetup(await api.mfaSetup());
      setCode("");
    } catch (err) {
      setError(detailOf(err, "Couldn't start setup. Try again."));
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      const res = await api.mfaConfirm(code.trim());
      setRecoveryCodes(res.recovery_codes);
      setSetup(null);
      setCode("");
      await refresh();
    } catch (err) {
      setError(detailOf(err, "That code doesn't match. Try the next one your app shows."));
    } finally {
      setBusy(false);
    }
  }

  async function turnOff() {
    setBusy(true);
    setError(null);
    try {
      await api.mfaDisable(code.trim());
      setCode("");
      setRecoveryCodes(null);
      await refresh();
    } catch (err) {
      setError(detailOf(err, "Couldn't turn MFA off."));
    } finally {
      setBusy(false);
    }
  }

  const enabled = me?.mfa_enabled === true;

  return (
    <div className="space-y-6">
      <AdminPageHeader
        title="Account Security"
        description="Protect your operator account with an authenticator app. Operator accounts can act across every workspace."
      />

      {loadError && <p className="text-sm text-rose-700">{loadError}</p>}

      <Card className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-[var(--accent-neon)]" aria-hidden />
            <h2 className="font-semibold">Two-step sign-in</h2>
          </div>
          {me && <Badge tone={enabled ? "success" : "warning"}>{enabled ? "On" : "Off"}</Badge>}
        </div>

        {recoveryCodes && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            <p className="font-semibold">Save these recovery codes now. They won&apos;t be shown again.</p>
            <p className="mt-1 text-xs">Each one signs you in once if you lose your authenticator.</p>
            <ul aria-label="Recovery codes" className="mt-3 grid grid-cols-2 gap-1 font-mono text-xs">
              {recoveryCodes.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
          </div>
        )}

        {me && !enabled && !setup && (
          <div className="space-y-3 text-sm text-[var(--text-dim)]">
            <p>After this, signing in needs your password and a code from your authenticator app.</p>
            <PrimaryButton onClick={begin} disabled={busy}>
              Set up authenticator app
            </PrimaryButton>
          </div>
        )}

        {setup && (
          <div className="space-y-3 text-sm">
            <ol className="list-decimal space-y-2 pl-5 text-[var(--text-dim)]">
              <li>
                In your authenticator app (1Password, Google Authenticator, Authy…), add an account with this setup key:
                <code className="mt-1 block break-all rounded-lg bg-[var(--background)] p-2 font-mono text-xs text-[var(--foreground)]">
                  {setup.secret}
                </code>
                <a className="text-xs text-[var(--accent-neon)] underline" href={setup.otpauth_uri}>
                  Or open it directly in an authenticator app on this device
                </a>
              </li>
              <li>Enter the 6-digit code it shows.</li>
            </ol>
            <div className="flex flex-wrap items-center gap-2">
              <Input
                aria-label="Authenticator code"
                inputMode="numeric"
                autoComplete="one-time-code"
                placeholder="123456"
                value={code}
                onChange={(e) => setCode(e.target.value)}
              />
              <PrimaryButton onClick={confirm} disabled={busy || code.trim().length < 6}>
                Turn on
              </PrimaryButton>
              <GhostButton onClick={() => setSetup(null)} disabled={busy}>
                Cancel
              </GhostButton>
            </div>
          </div>
        )}

        {enabled && (
          <div className="space-y-3 text-sm text-[var(--text-dim)]">
            <p className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-emerald-700" aria-hidden />
              Signing in needs your password and an authenticator code.
            </p>
            <p className="text-xs">
              Lost your device? Use a recovery code to sign in, then ask whoever runs the server to re-enroll you with{" "}
              <code className="font-mono">python -m app.cli enroll-mfa</code>.
            </p>
            <details className="text-xs">
              <summary className="cursor-pointer">Turn off two-step sign-in</summary>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <Input
                  aria-label="Current authenticator code"
                  inputMode="numeric"
                  placeholder="Current code"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                />
                <GhostButton onClick={turnOff} disabled={busy || code.trim().length < 6}>
                  Turn off
                </GhostButton>
              </div>
              <p className="mt-1">Not possible where the server requires MFA (staging and production).</p>
            </details>
          </div>
        )}

        {error && (
          <p role="alert" className="flex items-start gap-2 text-sm text-rose-700">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            {error}
          </p>
        )}
      </Card>
    </div>
  );
}
