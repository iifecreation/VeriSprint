export function HeroBackground() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      {/* Subtle architectural vertical curtain inspired by Oxnod + obsidian engineering grid */}
      <div className="bg-grid-mesh absolute inset-0 opacity-65 [mask-image:radial-gradient(ellipse_80%_70%_at_50%_20%,black,transparent)]" />
      <div className="mx-auto grid h-full max-w-7xl grid-cols-4 gap-0 px-6 opacity-35 sm:grid-cols-6">
        <div className="h-full border-l border-white/[0.04]" />
        <div className="h-full border-l border-white/[0.04]" />
        <div className="h-full border-l border-white/[0.05] bg-gradient-to-b from-[#4fb8c4]/[0.03] to-transparent" />
        <div className="h-full border-l border-white/[0.05] bg-gradient-to-b from-[#34d399]/[0.025] to-transparent" />
        <div className="hidden h-full border-l border-white/[0.04] sm:block" />
        <div className="hidden h-full border-x border-white/[0.04] sm:block" />
      </div>

      {/* Luminous drifting radial fields */}
      <div className="animate-blob-a absolute -top-36 -left-24 h-[32rem] w-[32rem] rounded-full bg-[#4fb8c4]/20 blur-3xl" />
      <div className="animate-blob-b absolute top-8 right-[-10rem] h-[28rem] w-[28rem] rounded-full bg-[#246670]/30 blur-3xl" />
      <div className="animate-blob-c absolute bottom-[-8rem] left-1/3 h-[30rem] w-[30rem] rounded-full bg-[#389aa6]/15 blur-3xl" />
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#5ed0dc]/40 to-transparent" />
    </div>
  );
}
