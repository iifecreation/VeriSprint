import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getPageByRoute } from "@/content/marketing/pages-data";
import { buildPageMetadata } from "@/lib/metadata";
import { PageRenderer } from "@/components/marketing/PageRenderer";

const ROUTE = "/sample-report";

export function generateMetadata(): Metadata {
  const spec = getPageByRoute(ROUTE);
  return spec ? buildPageMetadata(spec) : {};
}

export default function Page() {
  const spec = getPageByRoute(ROUTE);
  if (!spec) notFound();
  return <PageRenderer spec={spec} />;
}
