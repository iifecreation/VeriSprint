/**
 * Crisp Swiss architectural vertical hairlines matching Oxnod's structured canvas
 * rhythm — replaces generic glowing constellation node-mesh SVGs.
 */
export function ConstellationHero() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      <div className="bg-grid-mesh absolute inset-0 opacity-75 [mask-image:radial-gradient(ellipse_90%_75%_at_50%_15%,black,transparent)]" />
      <div className="mx-auto grid h-full max-w-7xl grid-cols-4 gap-0 px-6 sm:grid-cols-6">
        <div className="h-full border-l border-[#e4e6ef]/80" />
        <div className="h-full border-l border-[#e4e6ef]/80" />
        <div className="h-full border-l border-[#e4e6ef]/80" />
        <div className="h-full border-l border-[#e4e6ef]/80" />
        <div className="hidden h-full border-l border-[#e4e6ef]/80 sm:block" />
        <div className="hidden h-full border-x border-[#e4e6ef]/80 sm:block" />
      </div>
    </div>
  );
}
