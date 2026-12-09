"use client";

import { motion } from "framer-motion";
import { Card } from "./ui";

export function SkeletonBox({ className = "h-4 w-full" }: { className?: string }) {
  return <div aria-hidden className={`skeleton-block rounded-lg ${className}`} />;
}

export function StatGridSkeleton({ count = 3 }: { count?: number }) {
  const cols = count === 4 ? "sm:grid-cols-2 lg:grid-cols-4" : count === 2 ? "sm:grid-cols-2" : "sm:grid-cols-3";
  return (
    <div aria-busy="true" aria-label="Loading summary metrics" className={`grid grid-cols-1 gap-4 ${cols}`}>
      {Array.from({ length: count }).map((_, i) => (
        <Card key={i} className="space-y-3">
          <SkeletonBox className="h-3 w-24" />
          <SkeletonBox className="h-8 w-20" />
          <SkeletonBox className="h-3 w-32" />
        </Card>
      ))}
    </div>
  );
}

export function TicketListSkeleton({ count = 3 }: { count?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading tickets" className="space-y-4">
      {Array.from({ length: count }).map((_, i) => (
        <motion.div
          key={i}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, delay: i * 0.06 }}
        >
          <Card className="space-y-4">
            <div className="flex items-start justify-between gap-4">
              <div className="flex-1 space-y-2.5">
                <div className="flex items-center gap-2">
                  <SkeletonBox className="h-4 w-16 rounded-md" />
                  <SkeletonBox className="h-5 w-24 rounded-full" />
                </div>
                <SkeletonBox className="h-5 w-3/4" />
              </div>
              <SkeletonBox className="h-6 w-28 rounded-full" />
            </div>
            <SkeletonBox className="h-14 w-full rounded-xl" />
            <div className="flex gap-2 border-t border-[var(--line)] pt-3">
              <SkeletonBox className="h-7 w-28 rounded-full" />
              <SkeletonBox className="h-7 w-32 rounded-full" />
            </div>
          </Card>
        </motion.div>
      ))}
    </div>
  );
}

export function PanelGridSkeleton({ count = 2 }: { count?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading analytics panels" className="grid grid-cols-1 gap-6 md:grid-cols-2">
      {Array.from({ length: count }).map((_, i) => (
        <Card key={i} className="space-y-4">
          <div className="flex items-center justify-between">
            <SkeletonBox className="h-5 w-40" />
            <SkeletonBox className="h-5 w-20 rounded-full" />
          </div>
          <SkeletonBox className="h-3.5 w-2/3" />
          <div className="space-y-3 pt-2">
            <SkeletonBox className="h-9 w-full rounded-xl" />
            <SkeletonBox className="h-9 w-full rounded-xl" />
            <SkeletonBox className="h-9 w-5/6 rounded-xl" />
          </div>
        </Card>
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading table rows">
      <Card className="space-y-3">
        <div className="flex items-center justify-between border-b border-[var(--line)] pb-3">
          <SkeletonBox className="h-4 w-40" />
          <SkeletonBox className="h-4 w-24" />
        </div>
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="flex items-center justify-between gap-4 py-2">
            <div className="flex-1 space-y-1.5">
              <SkeletonBox className="h-4 w-1/2" />
              <SkeletonBox className="h-3 w-1/3" />
            </div>
            <SkeletonBox className="h-6 w-20 rounded-full" />
          </div>
        ))}
      </Card>
    </div>
  );
}
