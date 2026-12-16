"use client";

import { useId, useRef, useState } from "react";
import Link from "next/link";
import { API_BASE_URL, CONTACT_EMAIL } from "@/lib/config";

interface LeadFormProps {
  kind: "demo" | "contact";
}

const CONTACT_TOPICS = [
  { value: "demo_request", label: "Scoped audit / demo request" },
  { value: "enterprise", label: "Agency or team workflow" },
  { value: "security", label: "Security or privacy question" },
  { value: "bug_report", label: "Support / something looks wrong" },
  { value: "other", label: "General inquiry" },
] as const;

const DEMO_ROLES = [
  "Founder / Executive",
  "Software Agency Owner",
  "Engineering Lead",
  "AI Builder / Indie Developer",
  "Procurement / Vendor Reviewer",
  "Other",
] as const;

interface FieldErrors {
  name?: string;
  email?: string;
  message?: string;
}

export function LeadForm({ kind }: LeadFormProps) {
  const idPrefix = useId();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [organization, setOrganization] = useState("");
  const [role, setRole] = useState<string>(DEMO_ROLES[0]);
  const [reason, setReason] = useState<string>(kind === "demo" ? "demo_request" : "other");
  const [message, setMessage] = useState("");
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [errors, setErrors] = useState<FieldErrors>({});
  const [status, setStatus] = useState<"idle" | "submitting" | "accepted" | "rate_limited" | "error">("idle");
  const [serverMsg, setServerMsg] = useState<string | null>(null);
  const [referenceId, setReferenceId] = useState<string | null>(null);

  const nameRef = useRef<HTMLInputElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);
  const messageRef = useRef<HTMLTextAreaElement>(null);

  function validateAll(): FieldErrors {
    const next: FieldErrors = {};
    if (name.trim().length < 2) next.name = "Enter your name (at least 2 characters).";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) next.email = "Enter a valid email address.";
    if (message.trim().length < 10) {
      next.message =
        kind === "demo"
          ? "Briefly describe your project and verification goal (at least 10 characters)."
          : "Enter a message of at least 10 characters.";
    }
    return next;
  }

  function handleBlur(field: keyof FieldErrors) {
    setTouched((prev) => ({ ...prev, [field]: true }));
    setErrors(validateAll());
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setTouched({ name: true, email: true, message: true });
    const nextErrors = validateAll();
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) {
      if (nextErrors.name) nameRef.current?.focus();
      else if (nextErrors.email) emailRef.current?.focus();
      else if (nextErrors.message) messageRef.current?.focus();
      return;
    }

    setStatus("submitting");
    setServerMsg(null);

    const composedMessage =
      kind === "demo"
        ? `[Demo request] Role: ${role}${organization.trim() ? ` | Org: ${organization.trim()}` : ""}\n\n${message.trim()}`
        : `${organization.trim() ? `Org: ${organization.trim()}\n\n` : ""}${message.trim()}`;

    try {
      const res = await fetch(`${API_BASE_URL}/contact`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          email: email.trim(),
          reason: kind === "demo" ? "demo_request" : reason,
          message: composedMessage,
        }),
      });

      if (res.status === 429) {
        setStatus("rate_limited");
        setServerMsg("Too many requests. Please wait and try again.");
        return;
      }

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        setStatus("error");
        setServerMsg(
          typeof body?.detail === "string"
            ? body.detail
            : "We couldn't submit your request. Try again.",
        );
        return;
      }

      const data = await res.json().catch(() => ({}));
      setReferenceId(data?.id ? String(data.id) : null);
      setStatus("accepted");
      setName("");
      setEmail("");
      setOrganization("");
      setMessage("");
      setTouched({});
      setErrors({});
    } catch {
      setStatus("error");
      setServerMsg(`We couldn't reach the submission service. Try again or email ${CONTACT_EMAIL}.`);
    }
  }

  if (status === "accepted") {
    return (
      <div
        role="status"
        aria-live="polite"
        className="rounded-[var(--vs-radius-card)] border border-[var(--vs-verified)]/30 bg-[var(--vs-verified-bg)] p-8"
      >
        <h2 className="font-heading text-xl font-bold text-[var(--vs-ink)]">Your request was received.</h2>
        <p className="mt-2 text-sm leading-relaxed text-[var(--vs-text-secondary)]">
          Your submission has been saved in our intake queue. We do not promise an automated SLA; a human reviewer will
          follow up at the email address you provided.
        </p>
        {referenceId && (
          <p className="mt-3 font-mono text-xs text-[var(--vs-ink)]">
            Reference ID: <span>{referenceId}</span>
          </p>
        )}
        <button
          type="button"
          onClick={() => {
            setStatus("idle");
            setReferenceId(null);
          }}
          className="mt-5 inline-flex min-h-[44px] items-center rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-surface)] px-4 py-2 text-sm font-semibold text-[var(--vs-ink)] hover:bg-[var(--vs-canvas)]"
        >
          Send another request
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-5 rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-6 sm:p-8">
      <div className="rounded-xl border border-[var(--vs-warning)]/25 bg-[var(--vs-warning-bg)] px-4 py-3 text-xs leading-relaxed text-[var(--vs-warning)]">
        <strong>Do not include secrets, credentials, API keys, or confidential source code</strong> in this public form.
      </div>

      <div className="grid gap-5 sm:grid-cols-2">
        <div>
          <label htmlFor={`${idPrefix}-name`} className="block text-sm font-semibold text-[var(--vs-ink)]">
            Name <span aria-hidden="true" className="text-[var(--vs-danger)]">*</span>
          </label>
          <input
            ref={nameRef}
            id={`${idPrefix}-name`}
            name="name"
            type="text"
            autoComplete="name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            onBlur={() => handleBlur("name")}
            aria-invalid={Boolean(touched.name && errors.name)}
            aria-describedby={touched.name && errors.name ? `${idPrefix}-name-err` : undefined}
            className="mt-1.5 min-h-[44px] w-full rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-canvas)] px-3.5 py-2.5 text-sm text-[var(--vs-ink)] placeholder:text-[var(--vs-text-secondary)]/70"
            placeholder="Ada Lovelace"
          />
          {touched.name && errors.name && (
            <p id={`${idPrefix}-name-err`} className="mt-1.5 text-xs font-medium text-[var(--vs-danger)]">
              {errors.name}
            </p>
          )}
        </div>

        <div>
          <label htmlFor={`${idPrefix}-email`} className="block text-sm font-semibold text-[var(--vs-ink)]">
            Email <span aria-hidden="true" className="text-[var(--vs-danger)]">*</span>
          </label>
          <input
            ref={emailRef}
            id={`${idPrefix}-email`}
            name="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            onBlur={() => handleBlur("email")}
            aria-invalid={Boolean(touched.email && errors.email)}
            aria-describedby={touched.email && errors.email ? `${idPrefix}-email-err` : undefined}
            className="mt-1.5 min-h-[44px] w-full rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-canvas)] px-3.5 py-2.5 text-sm text-[var(--vs-ink)] placeholder:text-[var(--vs-text-secondary)]/70"
            placeholder="you@company.com"
          />
          {touched.email && errors.email && (
            <p id={`${idPrefix}-email-err`} className="mt-1.5 text-xs font-medium text-[var(--vs-danger)]">
              {errors.email}
            </p>
          )}
        </div>
      </div>

      <div className="grid gap-5 sm:grid-cols-2">
        <div>
          <label htmlFor={`${idPrefix}-org`} className="block text-sm font-semibold text-[var(--vs-ink)]">
            Organization <span className="font-normal text-[var(--vs-text-secondary)]">(optional)</span>
          </label>
          <input
            id={`${idPrefix}-org`}
            name="organization"
            type="text"
            autoComplete="organization"
            value={organization}
            onChange={(e) => setOrganization(e.target.value)}
            className="mt-1.5 min-h-[44px] w-full rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-canvas)] px-3.5 py-2.5 text-sm text-[var(--vs-ink)]"
            placeholder="Studio or company name"
          />
        </div>

        {kind === "demo" ? (
          <div>
            <label htmlFor={`${idPrefix}-role`} className="block text-sm font-semibold text-[var(--vs-ink)]">
              Role
            </label>
            <select
              id={`${idPrefix}-role`}
              name="role"
              value={role}
              onChange={(e) => setRole(e.target.value)}
              className="mt-1.5 min-h-[44px] w-full rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-canvas)] px-3.5 py-2.5 text-sm text-[var(--vs-ink)]"
            >
              {DEMO_ROLES.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>
        ) : (
          <div>
            <label htmlFor={`${idPrefix}-topic`} className="block text-sm font-semibold text-[var(--vs-ink)]">
              Topic
            </label>
            <select
              id={`${idPrefix}-topic`}
              name="reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="mt-1.5 min-h-[44px] w-full rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-canvas)] px-3.5 py-2.5 text-sm text-[var(--vs-ink)]"
            >
              {CONTACT_TOPICS.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <div>
        <label htmlFor={`${idPrefix}-msg`} className="block text-sm font-semibold text-[var(--vs-ink)]">
          {kind === "demo" ? "Project scope and verification goal" : "Message"}{" "}
          <span aria-hidden="true" className="text-[var(--vs-danger)]">*</span>
        </label>
        <textarea
          ref={messageRef}
          id={`${idPrefix}-msg`}
          name="message"
          rows={5}
          maxLength={2500}
          required
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onBlur={() => handleBlur("message")}
          aria-invalid={Boolean(touched.message && errors.message)}
          aria-describedby={touched.message && errors.message ? `${idPrefix}-msg-err` : undefined}
          className="mt-1.5 w-full rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-canvas)] px-3.5 py-2.5 text-sm text-[var(--vs-ink)] placeholder:text-[var(--vs-text-secondary)]/70"
          placeholder={
            kind === "demo"
              ? "What delivery decision are you preparing for (milestone sign-off, AI-built app audit, or pre-release review)?"
              : "How can we help?"
          }
        />
        {touched.message && errors.message && (
          <p id={`${idPrefix}-msg-err`} className="mt-1.5 text-xs font-medium text-[var(--vs-danger)]">
            {errors.message}
          </p>
        )}
      </div>

      <div aria-live="polite" role="status">
        {(status === "error" || status === "rate_limited") && serverMsg && (
          <p className="rounded-lg border border-[var(--vs-danger)]/25 bg-[var(--vs-danger-bg)] px-4 py-3 text-sm text-[var(--vs-danger)]">
            {serverMsg}
          </p>
        )}
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-xs text-[var(--vs-text-secondary)]">
          By submitting, you acknowledge our{" "}
          <Link href="/trust/data-handling" className="underline hover:text-[var(--vs-ink)]">
            data handling overview
          </Link>
          .
        </p>
        <button
          type="submit"
          disabled={status === "submitting"}
          className="inline-flex min-h-[48px] items-center justify-center rounded-[var(--vs-radius-control)] bg-[var(--vs-primary)] px-6 py-3 text-sm font-semibold text-white transition-colors hover:bg-[var(--vs-primary-hover)] disabled:opacity-60"
        >
          {status === "submitting" ? "Submitting…" : kind === "demo" ? "Submit request" : "Send message"}
        </button>
      </div>
    </form>
  );
}
