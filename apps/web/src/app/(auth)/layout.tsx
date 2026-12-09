import type { ReactNode } from "react";
import Image from "next/image";
import { MARKETING_URL } from "@/lib/config";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen flex flex-col bg-sky-gradient text-[var(--foreground)]">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-5">
        <a href={MARKETING_URL} className="inline-flex items-center gap-2.5 text-lg font-bold tracking-tight text-[var(--foreground)]">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--line)] bg-white shadow-xs">
            <Image src="/verisprint-color-logo.svg" alt="VeriSprint logo" width={24} height={22} className="h-5 w-auto" />
          </span>
          <span>VeriSprint</span>
        </a>

        <a
          href={MARKETING_URL}
          className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-strong)] bg-white/90 px-4 py-1.5 text-xs font-semibold text-[var(--text-muted)] shadow-xs transition-colors hover:bg-white hover:text-[var(--foreground)]"
        >
          <span aria-hidden="true">←</span>
          <span>Back to home</span>
        </a>
      </header>

      <div className="flex-1">{children}</div>
    </div>
  );
}
