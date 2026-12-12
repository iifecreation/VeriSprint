"use client";

import { useState } from "react";
import Image from "next/image";
import { api, apiErrorDetail } from "@/lib/api";
import { Input, PrimaryButton } from "@/components/ui";

/** Requests a password-reset email (`POST /auth/request-password-reset`).
 * The API answers the same way whether or not the email has an account, so
 * success always shows the same message. Errors (no email provider on this
 * server, rate limit) are shown as they are: they don't depend on the account,
 * and claiming a link was sent when none was would mislead (A06). */
export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await api.requestPasswordReset(email);
      setSent(true);
    } catch (err) {
      setError(apiErrorDetail(err, "Couldn't request a reset link. Try again in a few minutes."));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-[75vh] max-w-sm flex-col justify-center px-6 py-10">
      <div className="animate-fade-in-up rounded-3xl glass-card p-8">
        <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl border border-[var(--line)] bg-white shadow-xs">
          <Image src="/verisprint-color-logo.svg" alt="VeriSprint logo" width={28} height={26} className="h-6 w-auto" />
        </span>
          <h1 className="mt-4 text-2xl font-bold text-[var(--foreground)]">Reset your password</h1>

          {sent ? (
            <p className="mt-4 text-sm text-[var(--text-muted)]">
              If that email has an account, a reset link is on its way — it expires in 1 hour. Didn&apos;t get it?
              Check spam, or try again in a few minutes.
            </p>
          ) : (
            <>
              <p className="mt-1 text-sm text-[var(--text-muted)]">Enter your email and we&apos;ll send a link to set a new password.</p>
              <form onSubmit={handleSubmit} className="mt-6 space-y-4">
                <div>
                  <label htmlFor="forgot-email" className="block text-xs font-semibold text-[var(--text-dim)]">Email</label>
                  <Input
                    id="forgot-email"
                    type="email"
                    required
                    autoComplete="email"
                    placeholder="you@company.com"
                    className="mt-1.5 w-full"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>
                {error && (
                  <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-800">{error}</p>
                )}
                <PrimaryButton type="submit" disabled={loading} className="w-full">
                  {loading ? "Sending…" : "Send reset link"}
                </PrimaryButton>
              </form>
            </>
          )}

          <a href="/login" className="mt-6 block text-center text-xs text-[var(--text-dim)] hover:text-[var(--text-muted)]">
            Back to sign in
          </a>
      </div>
    </div>
  );
}
