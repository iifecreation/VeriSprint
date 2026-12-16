import type { Metadata } from "next";
import type { PageSpec } from "@/content/marketing/pages-data";
import { SITE_URL } from "@/lib/config";

export function buildPageMetadata(spec: PageSpec): Metadata {
  const canonicalUrl = `${SITE_URL}${spec.route === "/" ? "" : spec.route}`;
  const ogUrl = `${SITE_URL}${spec.ogImage}`;

  return {
    title: spec.metaTitle,
    description: spec.metaDescription,
    alternates: {
      canonical: canonicalUrl,
    },
    robots: spec.noindex
      ? { index: false, follow: false }
      : { index: true, follow: true },
    openGraph: {
      type: spec.template === "article" ? "article" : "website",
      url: canonicalUrl,
      title: spec.metaTitle,
      description: spec.metaDescription,
      siteName: "VeriSprint",
      images: [
        {
          url: ogUrl,
          width: 1200,
          height: 630,
          alt: `VeriSprint — ${spec.name}`,
        },
      ],
    },
    twitter: {
      card: "summary_large_image",
      title: spec.metaTitle,
      description: spec.metaDescription,
      images: [ogUrl],
    },
  };
}

export function buildOrganizationJsonLd() {
  return {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: "VeriSprint",
    url: SITE_URL,
    description:
      "Independent software delivery assurance platform. Verify software claims against requirements, code, and authorized runtime evidence.",
  };
}

export function buildWebSiteJsonLd() {
  return {
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: "VeriSprint",
    url: SITE_URL,
    description: "Don't just trust that it's built. Verify it.",
  };
}

export function buildArticleJsonLd(spec: PageSpec) {
  return {
    "@context": "https://schema.org",
    "@type": "Article",
    headline: spec.h1,
    description: spec.metaDescription,
    url: `${SITE_URL}${spec.route}`,
    author: {
      "@type": "Organization",
      name: "VeriSprint",
    },
    publisher: {
      "@type": "Organization",
      name: "VeriSprint",
    },
  };
}

export function buildBreadcrumbJsonLd(crumbs: Array<{ name: string; href: string }>) {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: crumbs.map((c, idx) => ({
      "@type": "ListItem",
      position: idx + 1,
      name: c.name,
      item: `${SITE_URL}${c.href === "/" ? "" : c.href}`,
    })),
  };
}
