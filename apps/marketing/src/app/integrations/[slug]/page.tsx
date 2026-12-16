import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getPageByRoute, getPagesByPrefix } from "@/content/marketing/pages-data";
import { buildPageMetadata } from "@/lib/metadata";
import { PageRenderer } from "@/components/marketing/PageRenderer";

const PREFIX = "/integrations";

export const dynamicParams = false;

export function generateStaticParams() {
  return getPagesByPrefix(PREFIX).map((p) => ({
    slug: p.route.slice(PREFIX.length + 1),
  }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const spec = getPageByRoute(`${PREFIX}/${slug}`);
  return spec ? buildPageMetadata(spec) : {};
}

export default async function Page({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const spec = getPageByRoute(`${PREFIX}/${slug}`);
  if (!spec) notFound();
  return <PageRenderer spec={spec} />;
}
