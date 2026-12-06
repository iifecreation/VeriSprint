/**
 * Clean Oxnod-inspired Swiss architectural guide rails on light studio paper —
 * zero AI blur-blobs or glowing neon orbs.
 */
export function HeroBackground() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      <div className="bg-grid-mesh absolute inset-0 opacity-70 [mask-image:radial-gradient(ellipse_85%_70%_at_50%_20%,black,transparent)]" />
      <div className="mx-auto grid h-full max-w-7xl grid-cols-4 gap-0 px-6 sm:grid-cols-6">
        <div className="h-full border-l border-[#e7e9f0]/70" />
        <div className="h-full border-l border-[#e7e9f0]/70" />
        <div className="h-full border-l border-[#e7e9f0]/70" />
        <div className="h-full border-l border-[#e7e9f0]/70" />
        <div className="hidden h-full border-l border-[#e7e9f0]/70 sm:block" />
        <div className="hidden h-full border-x border-[#e7e9f0]/70 sm:block" />
      </div>
    </div>
  );
}
