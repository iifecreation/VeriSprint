import { describe, expect, it } from "vitest";
import { gatewayLine } from "../gateway";

describe("gatewayLine (R15)", () => {
  it("says what was observed instead of claiming a connection", () => {
    expect(gatewayLine("Stripe", false, null, 0)).toBe("Stripe ✗, no webhooks received");
    const line = gatewayLine("Stripe", true, "2026-12-12T09:00:00Z", 2);
    expect(line.startsWith("Stripe ✓, last webhook ")).toBe(true);
    expect(line.endsWith(", 2 failed in 24h")).toBe(true);
    expect(gatewayLine("Paystack", true, null, 0)).not.toMatch(/connected/i);
  });
});
