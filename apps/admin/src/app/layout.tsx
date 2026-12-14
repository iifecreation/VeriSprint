import type { Metadata } from "next";
import { connection } from "next/server";
import { Geist_Mono, Inter, Manrope } from "next/font/google";
import { NetworkBanner } from "@/components/NetworkBanner";
import "./globals.css";

const manrope = Manrope({
  variable: "--font-heading",
  subsets: ["latin"],
  weight: ["500", "600", "700", "800"],
});

const inter = Inter({
  variable: "--font-sans",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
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
    <html lang="en" className={`${manrope.variable} ${inter.variable} ${geistMono.variable} antialiased`}>
      <body className="min-h-screen bg-[var(--background)] text-[var(--foreground)] antialiased">
        <NetworkBanner />
        {children}
      </body>
    </html>
  );
}
