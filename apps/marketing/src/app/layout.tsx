import type { Metadata } from "next";
import { Geist_Mono, Inter, Manrope } from "next/font/google";
import { Nav } from "@/components/Nav";
import { Footer } from "@/components/Footer";
import { CookieConsent } from "@/components/CookieConsent";
import { SITE_URL } from "@/lib/config";
import { buildOrganizationJsonLd, buildWebSiteJsonLd } from "@/lib/metadata";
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
  metadataBase: new URL(SITE_URL),
  title: {
    default: "VeriSprint — Software Delivery Assurance",
    template: "%s",
  },
  description:
    "Don't just trust that it's built. Verify it. Independent software delivery assurance from requirements, code, and authorized checks.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const structuredData = [buildOrganizationJsonLd(), buildWebSiteJsonLd()];
  return (
    <html lang="en" className={`${manrope.variable} ${inter.variable} ${geistMono.variable} antialiased`}>
      <body className="flex min-h-screen flex-col bg-[var(--vs-canvas)] text-[var(--vs-ink)]">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-lg focus:bg-[var(--vs-ink)] focus:px-4 focus:py-2.5 focus:text-sm focus:font-semibold focus:text-white"
        >
          Skip to main content
        </a>
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData).replace(/</g, "\\u003c") }}
        />
        <Nav />
        <main id="main-content" className="flex-1">
          {children}
        </main>
        <Footer />
        <CookieConsent />
      </body>
    </html>
  );
}
