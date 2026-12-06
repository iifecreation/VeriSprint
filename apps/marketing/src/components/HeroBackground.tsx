export function HeroBackground() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      <div className="bg-grid-mesh absolute inset-0 opacity-60 [mask-image:radial-gradient(ellipse_75%_65%_at_50%_20%,black,transparent)]" />
      <div className="animate-blob-a absolute -top-36 -left-24 h-[30rem] w-[30rem] rounded-full bg-[#4fb8c4]/18 blur-3xl" />
      <div className="animate-blob-b absolute top-8 right-[-10rem] h-[26rem] w-[26rem] rounded-full bg-[#246670]/28 blur-3xl" />
      <div className="animate-blob-c absolute bottom-[-8rem] left-1/3 h-[28rem] w-[28rem] rounded-full bg-[#389aa6]/14 blur-3xl" />
    </div>
  );
}
