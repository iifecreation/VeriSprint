"use client";

import type { ReactNode } from "react";
import { Accordion, Dialog, Tabs, Tooltip } from "radix-ui";
import { ChevronDown, Printer, X } from "lucide-react";
import { cn } from "@/lib/utils";

/* -------------------------------------------------------------------------- */
/*  Radix Accessible Tabs                                                     */
/* -------------------------------------------------------------------------- */
export function DsTabs({
  defaultValue,
  items,
  className,
}: {
  defaultValue: string;
  items: { value: string; label: string; content: ReactNode }[];
  className?: string;
}) {
  return (
    <Tabs.Root defaultValue={defaultValue} className={cn("w-full", className)}>
      <Tabs.List className="inline-flex flex-wrap items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface-raised)] p-1">
        {items.map((item) => (
          <Tabs.Trigger
            key={item.value}
            value={item.value}
            className="rounded-full px-4 py-2 text-xs font-semibold text-[var(--text-muted)] transition-colors data-[state=active]:bg-[#014251] data-[state=active]:text-white hover:text-[var(--foreground)] cursor-pointer"
          >
            {item.label}
          </Tabs.Trigger>
        ))}
      </Tabs.List>
      {items.map((item) => (
        <Tabs.Content key={item.value} value={item.value} className="mt-5 focus:outline-none">
          {item.content}
        </Tabs.Content>
      ))}
    </Tabs.Root>
  );
}

/* -------------------------------------------------------------------------- */
/*  Radix Accessible Accordion (FAQ / Disclosure)                             */
/* -------------------------------------------------------------------------- */
export function DsAccordion({
  items,
  className,
}: {
  items: { value: string; trigger: string; content: ReactNode }[];
  className?: string;
}) {
  return (
    <Accordion.Root type="single" collapsible className={cn("divide-y divide-[var(--line)] rounded-[var(--radius-card)] border border-[var(--line)] bg-[var(--surface)]", className)}>
      {items.map((item) => (
        <Accordion.Item key={item.value} value={item.value} className="px-5">
          <Accordion.Header>
            <Accordion.Trigger className="group flex w-full items-center justify-between py-4 text-left text-sm font-semibold text-[var(--foreground)] cursor-pointer">
              <span>{item.trigger}</span>
              <ChevronDown className="h-4 w-4 text-[var(--text-dim)] transition-transform duration-200 group-data-[state=open]:rotate-180" aria-hidden />
            </Accordion.Trigger>
          </Accordion.Header>
          <Accordion.Content className="pb-4 text-sm leading-relaxed text-[var(--text-muted)]">
            {item.content}
          </Accordion.Content>
        </Accordion.Item>
      ))}
    </Accordion.Root>
  );
}

/* -------------------------------------------------------------------------- */
/*  Radix Accessible Dialog                                                   */
/* -------------------------------------------------------------------------- */
export function DsDialog({
  trigger,
  title,
  description,
  children,
}: {
  trigger: ReactNode;
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <Dialog.Root>
      <Dialog.Trigger asChild>{trigger}</Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-[var(--radius-card)] border border-[var(--line)] bg-[var(--surface)] p-6 shadow-2xl">
          <div className="flex items-start justify-between gap-4">
            <div>
              <Dialog.Title className="font-heading text-lg font-bold text-[var(--foreground)]">{title}</Dialog.Title>
              {description && (
                <Dialog.Description className="mt-1 text-xs text-[var(--text-muted)]">{description}</Dialog.Description>
              )}
            </div>
            <Dialog.Close
              aria-label="Close dialog"
              className="rounded-lg p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)] cursor-pointer"
            >
              <X className="h-4 w-4" aria-hidden />
            </Dialog.Close>
          </div>
          <div className="mt-4">{children}</div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/* -------------------------------------------------------------------------- */
/*  Radix Accessible Tooltip                                                  */
/* -------------------------------------------------------------------------- */
export function DsTooltip({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Tooltip.Provider delayDuration={180}>
      <Tooltip.Root>
        <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
        <Tooltip.Portal>
          <Tooltip.Content
            sideOffset={6}
            className="z-50 rounded-lg bg-[#111318] px-3 py-1.5 text-xs font-medium text-white shadow-lg"
          >
            {label}
            <Tooltip.Arrow className="fill-[#111318]" />
          </Tooltip.Content>
        </Tooltip.Portal>
      </Tooltip.Root>
    </Tooltip.Provider>
  );
}

/* -------------------------------------------------------------------------- */
/*  Product Showcase Frames & Legal Document Layout                           */
/* -------------------------------------------------------------------------- */
export function BrowserFrame({
  url = "app.verisprint.dev/assurance",
  className,
  children,
}: {
  url?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={cn("overflow-hidden rounded-[var(--radius-showcase)] border border-[var(--line)] bg-[var(--surface)] shadow-[var(--shadow-soft)]", className)}>
      <div className="flex items-center justify-between border-b border-[var(--line)] bg-[var(--surface-raised)] px-4 py-3">
        <div className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-400/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-amber-400/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/80" />
        </div>
        <span className="rounded-md border border-[var(--line)] bg-white px-3 py-0.5 font-mono text-[11px] text-[var(--text-dim)]">
          {url}
        </span>
        <span className="w-10" aria-hidden />
      </div>
      <div className="p-6">{children}</div>
    </div>
  );
}

export function LegalDocumentLayout({
  title,
  effectiveDate,
  children,
}: {
  title: string;
  effectiveDate: string;
  children: ReactNode;
}) {
  return (
    <article className="mx-auto max-w-[var(--container-article)] px-[var(--page-gutter)] py-16">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--line)] pb-6">
        <div>
          <h1 className="font-heading text-[length:var(--text-page)] font-bold tracking-tight text-[var(--foreground)]">
            {title}
          </h1>
          <p className="mt-2 font-mono text-xs text-[var(--text-dim)]">Effective date: {effectiveDate}</p>
        </div>
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-strong)] bg-white px-4 py-2 text-xs font-semibold text-[var(--foreground)] hover:bg-[var(--surface-raised)] cursor-pointer print:hidden"
        >
          <Printer className="h-3.5 w-3.5" aria-hidden />
          Print document
        </button>
      </div>
      <div className="mt-8 space-y-5 text-sm leading-relaxed text-[var(--text-muted)]">{children}</div>
    </article>
  );
}
