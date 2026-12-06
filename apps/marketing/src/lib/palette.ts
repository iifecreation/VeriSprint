/**
 * Studio light-canvas card icon chip accents — crisp tinted wells with high-contrast
 * dark ink foreground text so cards feel physical and legible on #ffffff paper.
 */
export const CARD_ACCENTS = [
  { bg: "bg-teal-50 ring-1 ring-teal-200/80", text: "text-teal-800", border: "border-t-teal-600" },
  { bg: "bg-indigo-50 ring-1 ring-indigo-200/80", text: "text-indigo-800", border: "border-t-indigo-600" },
  { bg: "bg-amber-50 ring-1 ring-amber-200/80", text: "text-amber-800", border: "border-t-amber-600" },
  { bg: "bg-rose-50 ring-1 ring-rose-200/80", text: "text-rose-800", border: "border-t-rose-600" },
  { bg: "bg-sky-50 ring-1 ring-sky-200/80", text: "text-sky-800", border: "border-t-sky-600" },
  { bg: "bg-emerald-50 ring-1 ring-emerald-200/80", text: "text-emerald-800", border: "border-t-emerald-600" },
] as const;

export function cardAccent(index: number) {
  return CARD_ACCENTS[((index % CARD_ACCENTS.length) + CARD_ACCENTS.length) % CARD_ACCENTS.length];
}
