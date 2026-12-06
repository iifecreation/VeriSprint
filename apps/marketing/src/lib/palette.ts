/**
 * Dark-canvas card icon chip accents — translucent tint + luminous foreground text
 * + specular border accent so each feature/persona card reads distinctly on #0c1518 surfaces.
 */
export const CARD_ACCENTS = [
  { bg: "bg-teal-500/15 ring-1 ring-teal-400/25", text: "text-teal-300", border: "border-t-teal-400" },
  { bg: "bg-violet-500/15 ring-1 ring-violet-400/25", text: "text-violet-300", border: "border-t-violet-400" },
  { bg: "bg-amber-500/15 ring-1 ring-amber-400/25", text: "text-amber-300", border: "border-t-amber-400" },
  { bg: "bg-rose-500/15 ring-1 ring-rose-400/25", text: "text-rose-300", border: "border-t-rose-400" },
  { bg: "bg-sky-500/15 ring-1 ring-sky-400/25", text: "text-sky-300", border: "border-t-sky-400" },
  { bg: "bg-emerald-500/15 ring-1 ring-emerald-400/25", text: "text-emerald-300", border: "border-t-emerald-400" },
] as const;

export function cardAccent(index: number) {
  return CARD_ACCENTS[((index % CARD_ACCENTS.length) + CARD_ACCENTS.length) % CARD_ACCENTS.length];
}
