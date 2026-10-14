/**
 * Three large, blurred, slowly-drifting color blobs behind hero content —
 * pure CSS animation (see the blob-drift keyframes in globals.css), so it's
 * always running from first paint with no scroll trigger or JS framework to
 * depend on. Absolutely positioned, `pointer-events-none`, sits behind
 * `relative z-10+` content in the same section.
 *
 * Light-theme tuning: a glow-on-dark treatment (bright color at low
 * opacity) doesn't read the same way on white — the blobs need higher
 * opacity to be visible at all, pulled from soft, slightly-varied teal
 * tints (not just one flat tone repeated three times) so the hero reads as
 * a gentle color wash rather than a visible flat-colored circle.
 */
export function HeroBackground() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      <div className="animate-blob-a absolute -top-32 -left-24 h-[28rem] w-[28rem] rounded-full bg-[#4fb8c4]/25 blur-3xl" />
      <div className="animate-blob-b absolute top-10 right-[-10rem] h-[24rem] w-[24rem] rounded-full bg-[#a8e0e6]/40 blur-3xl" />
      <div className="animate-blob-c absolute bottom-[-8rem] left-1/3 h-[26rem] w-[26rem] rounded-full bg-[#d4f0ef]/60 blur-3xl" />
    </div>
  );
}
