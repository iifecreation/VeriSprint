import type { Metadata } from "next";
import { connection } from "next/server";
import { Geist_Mono, Nunito } from "next/font/google";
import { AppShell } from "@/components/AppShell";
import "./globals.css";

const nunito = Nunito({
  variable: "--font-sans",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
});

const geistMono = Geist_Mono({
  variable: "--font-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "VeriSprint — Software Delivery Assurance",
  description: "Independently verify software delivered by developers, contractors, and AI coding agents — backed by commit and PR evidence.",
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // Render per request: the CSP nonce (src/proxy.ts) only exists at request time.
  await connection();
  return (
    <html
      lang="en"
      className={`${nunito.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full bg-[var(--background)] text-[var(--foreground)]">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
