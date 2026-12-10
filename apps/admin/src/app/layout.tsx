import type { Metadata } from "next";
import { connection } from "next/server";
import { Geist_Mono, Nunito } from "next/font/google";
import { NetworkBanner } from "@/components/NetworkBanner";
import "./globals.css";

const nunito = Nunito({
  variable: "--font-sans",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
});
const geistMono = Geist_Mono({ variable: "--font-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "VeriSprint Operator Console",
  description: "Internal operator console — cross-tenant workspace, billing, and system-health administration.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // Render per request: the CSP nonce (src/proxy.ts) only exists at request time.
  await connection();
  return (
    <html lang="en" className={`${nunito.variable} ${geistMono.variable} antialiased`}>
      <body className="min-h-screen bg-[var(--background)] text-[var(--foreground)] antialiased">
        <NetworkBanner />
        {children}
      </body>
    </html>
  );
}
