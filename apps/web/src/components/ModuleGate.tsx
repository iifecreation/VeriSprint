"use client";

import type { ReactNode } from "react";
import { FeatureDisabledState, PageContainer } from "@/components/ui";
import { isNavLinkVisible, useModuleFlags } from "@/lib/moduleFlags";

/**
 * Renders a hidden-by-default module only when the server has it on for this
 * workspace; otherwise an explanation instead of a page full of 403s. Old
 * bookmarks keep working and say why the page is empty.
 */
export function ModuleGate({ href, feature, children }: { href: string; feature: string; children: ReactNode }) {
  const flags = useModuleFlags();
  if (flags === null) return null;
  if (!isNavLinkVisible(href, flags)) {
    return (
      <PageContainer>
        <div className="mt-8">
          <FeatureDisabledState
            feature={feature}
            description="This optional module is off for your workspace. A workspace owner can ask VeriSprint support to enable it. Existing data is kept."
          />
        </div>
      </PageContainer>
    );
  }
  return <>{children}</>;
}
