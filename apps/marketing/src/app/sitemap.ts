import type { MetadataRoute } from "next";
import { getPublishedPages } from "@/content/marketing/pages-data";
import { SITE_URL } from "@/lib/config";

export default function sitemap(): MetadataRoute.Sitemap {
  return getPublishedPages().map((page) => ({
    url: `${SITE_URL}${page.route === "/" ? "" : page.route}`,
    changeFrequency: page.route === "/" || page.route === "/status" ? "weekly" : "monthly",
    priority: page.route === "/" ? 1.0 : 0.7,
  }));
}
