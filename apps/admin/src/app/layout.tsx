import type { Metadata } from "next";
import { DM_Sans, Geist_Mono } from "next/font/google";
import { NetworkBanner } from "@/components/NetworkBanner";
import "./globals.css";

const dmSans = DM_Sans({
  variable: "--font-sans",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});
const geistMono = Geist_Mono({ variable: "--font-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "VeriSprint Operator Console",
  description: "Internal operator console — cross-tenant workspace, billing, and system-health administration.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${dmSans.variable} ${geistMono.variable} antialiased`}>
      <body className="min-h-screen bg-[var(--background)] text-[var(--foreground)] antialiased">
        <NetworkBanner />
        {children}
      </body>
    </html>
  );
}
