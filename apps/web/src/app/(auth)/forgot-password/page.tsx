"use client";

import { useState } from "react";
import Image from "next/image";
import { api } from "@/lib/api";
import { Input, PrimaryButton } from "@/components/ui";

/** Requests a password-reset email (`POST /auth/request-password-reset`).
 * Always shows the same success message regardless of whether the email
 * matched an account — the API itself doesn't reveal that either, so the
 * frontend shouldn't leak it via a different UI state. */
export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      await api.requestPasswordReset(email);
    } finally {
      // Same outcome shown either way — see the docstring above.
      setSent(true);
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
