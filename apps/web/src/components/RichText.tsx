import type { ReactNode } from "react";

const UUID_REF = /\[([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\]/g;

/** Inline **bold** and `code`, as React nodes (never raw HTML). */
function renderInline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("`") && part.endsWith("`"))
      return (
        <code key={i} className="rounded bg-[#eef5f6] px-1 font-mono text-[12px]">
          {part.slice(1, -1)}
        </code>
      );
    return part;
  });
}

/** Light Markdown for AI-written text (chat answers, standups, reports):
 * headings, bullets, bold and code, rendered as React nodes — never raw
 * HTML. Evidence IDs become numbered references matching `citations`. */
export function RichText({ text, citations = [], className = "" }: { text: string; citations?: { id: string }[]; className?: string }) {
  const numberFor = new Map(citations.map((c, i) => [c.id, i + 1]));
  const byPrefix = new Map(citations.map((c, i) => [c.id.slice(0, 8), i + 1]));
  const withRefs = text
    .replace(UUID_REF, (_, id: string) => (numberFor.has(id) ? `[${numberFor.get(id)}]` : ""))
    // Older answers sometimes cite an 8-character prefix instead.
    .replace(/\[([0-9a-f]{8})\]/g, (m, prefix: string) => (byPrefix.has(prefix) ? `[${byPrefix.get(prefix)}]` : m));
  const blocks: ReactNode[] = [];
  let bullets: string[] = [];
  const flush = () => {
    if (bullets.length) {
      blocks.push(
        <ul key={`ul-${blocks.length}`} className="my-1.5 list-disc space-y-1 pl-5">
          {bullets.map((b, i) => (
            <li key={i}>{renderInline(b)}</li>
          ))}
        </ul>,
      );
      bullets = [];
    }
  };
  withRefs.split("\n").forEach((raw, i) => {
    const line = raw.trimEnd();
    const bullet = line.match(/^\s*[-*]\s+(.*)$/);
    if (bullet) {
      bullets.push(bullet[1]);
      return;
    }
    flush();
    const heading = line.match(/^#{1,4}\s+(.*)$/);
    if (heading) blocks.push(<p key={i} className="mt-3 font-semibold text-[var(--foreground)]">{renderInline(heading[1])}</p>);
    else if (line.trim()) blocks.push(<p key={i} className="mt-1.5 leading-relaxed">{renderInline(line)}</p>);
  });
  flush();
  return <div className={className}>{blocks}</div>;
}
