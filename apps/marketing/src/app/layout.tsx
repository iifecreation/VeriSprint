import type { Metadata } from "next";
import { Geist_Mono, Inter, Manrope } from "next/font/google";
import { Nav } from "@/components/Nav";
import { Footer } from "@/components/Footer";
import { SmoothScrollProvider } from "@/components/SmoothScrollProvider";
import { CookieConsent } from "@/components/CookieConsent";
import "./globals.css";

const manrope = Manrope({
  variable: "--font-heading",
  subsets: ["latin"],
  weight: ["500", "600", "700", "800"],
});

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "VeriSprint — Software Delivery Assurance",
  description:
    "Don't just trust that it's built. Verify it. Independently verify software delivered by developers, contractors, and AI coding agents with an auditable Evidence Ledger before you approve, pay, or deploy.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${manrope.variable} ${inter.variable} ${geistMono.variable} antialiased`}>
      <body className="flex min-h-screen flex-col bg-[var(--background)] text-[var(--foreground)]">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-lg focus:bg-[var(--foreground)] focus:px-4 focus:py-2.5 focus:text-sm focus:font-semibold focus:text-[var(--background)]"
        >
          Skip to main content
        </a>
        <Nav />
        <SmoothScrollProvider>
          <main id="main-content" className="flex-1">
            {children}
          </main>
        </SmoothScrollProvider>
        <Footer />
        <CookieConsent />
      </body>
    </html>
  );
}
