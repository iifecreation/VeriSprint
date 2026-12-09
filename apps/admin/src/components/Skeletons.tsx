"use client";

import React from "react";

export function SkeletonBox({ className = "" }: { className?: string }) {
  return <div className={`skeleton-block rounded-lg ${className}`} aria-hidden="true" />;
}

export function StatGridSkeleton({ count = 4 }: { count?: number }) {
  const gridCols =
    count === 3
      ? "sm:grid-cols-3"
      : count === 2
        ? "sm:grid-cols-2"
        : "sm:grid-cols-2 lg:grid-cols-4";
  return (
    <div className={`grid grid-cols-1 gap-4 ${gridCols}`} aria-busy="true" aria-label="Loading summary statistics">
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="animate-fade-in-up studio-card rounded-2xl p-5"
          style={{ animationDelay: `${idx * 45}ms` }}
        >
          <SkeletonBox className="h-3 w-24" />
          <SkeletonBox className="mt-3 h-7 w-20" />
          <SkeletonBox className="mt-2 h-3 w-32" />
        </div>
      ))}
    </div>
  );
}

export function ListSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading items">
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="animate-fade-in-up studio-card rounded-2xl p-4"
          style={{ animationDelay: `${idx * 45}ms` }}
        >
          <div className="flex items-start justify-between gap-4">
            <div className="flex-1 space-y-2">
              <SkeletonBox className="h-3.5 w-32" />
              <SkeletonBox className="h-4 w-3/4" />
              <SkeletonBox className="h-3 w-1/2" />
            </div>
            <SkeletonBox className="h-6 w-20 rounded-full" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <div
      className="studio-card overflow-hidden rounded-2xl"
      aria-busy="true"
      aria-label="Loading table rows"
    >
      <div className="flex items-center justify-between border-b border-[var(--line)] px-5 py-3.5">
        <SkeletonBox className="h-3 w-28" />
        <SkeletonBox className="h-3 w-20" />
        <SkeletonBox className="h-3 w-24" />
        <SkeletonBox className="h-3 w-16" />
      </div>
      <div className="divide-y divide-[var(--line)]">
        {Array.from({ length: rows }).map((_, idx) => (
          <div
            key={idx}
            className="animate-fade-in-up flex items-center justify-between gap-4 px-5 py-4"
            style={{ animationDelay: `${idx * 35}ms` }}
          >
            <SkeletonBox className="h-4 w-1/4" />
            <SkeletonBox className="h-4 w-1/5" />
            <SkeletonBox className="h-5 w-16 rounded-full" />
            <SkeletonBox className="h-4 w-14" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function PanelGridSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="grid gap-4 md:grid-cols-2" aria-busy="true" aria-label="Loading panels">
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="animate-fade-in-up studio-card space-y-3 rounded-2xl p-5"
          style={{ animationDelay: `${idx * 45}ms` }}
        >
          <SkeletonBox className="h-4 w-40" />
          <SkeletonBox className="h-3.5 w-full" />
          <SkeletonBox className="h-3.5 w-4/5" />
          <SkeletonBox className="h-8 w-28 rounded-full" />
        </div>
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  body,
  action,
  icon,
}: {
  title: string;
  body?: string;
  action?: React.ReactNode;
  icon?: React.ReactNode;
}) {
  return (
    <div className="animate-fade-in-up studio-card rounded-2xl px-6 py-10 text-center">
      <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--surface-raised)] text-[var(--text-dim)]">
        {icon ?? (
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7} className="h-5 w-5" aria-hidden="true">
            <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25H12" />
          </svg>
        )}
      </div>
      <p className="text-sm font-semibold text-[var(--foreground)]">{title}</p>
      {body && <p className="mx-auto mt-1.5 max-w-md text-xs text-[var(--text-dim)]">{body}</p>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}
