"use client";

import { useEffect } from "react";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { bootstrapSession } from "@/lib/auth";
import { LoadingState } from "@/components/ui";

/**
 * The product app's own root is just a redirect now — apps/marketing is the
 * real public front door (features, pricing, security, etc.), and this app
 * exists for signed-in users. Avoids maintaining two different homepages
 * that both try to explain what VeriSprint is.
 */
export default function HomePage() {
  const router = useRouter();

  useEffect(() => {
    queueMicrotask(async () => {
      // The in-memory token is empty on a hard reload, so the redirect has
      // to ask the backend (httpOnly refresh cookie) which way to send the
      // visitor.
      const token = await bootstrapSession();
      router.replace(token ? "/dashboard" : "/login");
    });
  }, [router]);

  return (
    <div className="min-h-screen bg-sky-gradient flex flex-col items-center justify-center gap-4 px-6">
      <span className="inline-flex h-12 w-12 items-center justify-center rounded-xl border border-[var(--line)] bg-white shadow-xs">
        <Image src="/verisprint-color-logo.svg" alt="VeriSprint logo" width={30} height={28} className="h-7 w-auto" />
      </span>
      <LoadingState label="Opening your workspace…" />
    </div>
  );
}
