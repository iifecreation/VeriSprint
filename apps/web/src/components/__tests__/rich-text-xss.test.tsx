import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render } from "@testing-library/react";
import { RichText } from "@/components/RichText";

afterEach(cleanup);

/** R18: AI-written and user-supplied text (chat answers, standups, reports)
 * is rendered as text, never as markup, whatever it contains. */
const PAYLOADS = [
  "<script>window.__xss = 1</script>",
  "<img src=x onerror=\"window.__xss = 1\">",
  "- <svg onload=window.__xss=1>",
  "**<iframe src=\"javascript:window.__xss=1\"></iframe>**",
  "`<a href=\"javascript:window.__xss=1\">click</a>`",
  "## <details open ontoggle=window.__xss=1>",
  "[click me](javascript:window.__xss=1)",
];

describe("RichText", () => {
  it("renders injection payloads as inert text", () => {
    const w = window as unknown as { __xss?: number };
    const alert = vi.spyOn(window, "alert").mockImplementation(() => {});
    const { container } = render(<RichText text={PAYLOADS.join("\n")} />);
    expect(container.querySelector("script, img, svg, iframe, a, details, [onerror], [onload], [ontoggle]")).toBeNull();
    for (const p of ["<script>", "<img src=x", "<svg onload", "javascript:window.__xss=1"]) {
      expect(container.textContent).toContain(p);
    }
    expect(w.__xss).toBeUndefined();
    expect(alert).not.toHaveBeenCalled();
  });
});
