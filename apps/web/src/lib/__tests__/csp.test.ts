import { describe, expect, it } from "vitest";
import { buildContentSecurityPolicy } from "../csp";

const directives = (csp: string) =>
  Object.fromEntries(
    csp.split("; ").map((d) => {
      const [name, ...values] = d.split(" ");
      return [name, values];
    }),
  );

describe("buildContentSecurityPolicy", () => {
  const prod = directives(buildContentSecurityPolicy({ nonce: "abc123==", apiOrigin: "https://api.verisprint.test", isDev: false }));

  it("allows scripts only by nonce in production (no unsafe-inline or unsafe-eval)", () => {
    expect(prod["script-src"]).toEqual(["'self'", "'nonce-abc123=='", "'strict-dynamic'"]);
  });

  it("locks down framing, plugins, base and form targets", () => {
    expect(prod["frame-ancestors"]).toEqual(["'none'"]);
    expect(prod["object-src"]).toEqual(["'none'"]);
    expect(prod["base-uri"]).toEqual(["'self'"]);
    expect(prod["form-action"]).toEqual(["'self'"]);
    expect(prod).toHaveProperty("upgrade-insecure-requests");
  });

  it("allows https images (agency logos) but never plain http", () => {
    expect(prod["img-src"]).toEqual(["'self'", "data:", "blob:", "https:"]);
  });

  it("lets the browser reach only this origin and the API", () => {
    expect(prod["connect-src"]).toEqual(["'self'", "https://api.verisprint.test"]);
  });

  it("adds dev-only allowances only in development", () => {
    const dev = directives(buildContentSecurityPolicy({ nonce: "n", apiOrigin: "http://localhost:58000", isDev: true }));
    expect(dev["script-src"]).toContain("'unsafe-eval'");
    expect(dev["connect-src"].some((v: string) => v.startsWith("ws://"))).toBe(true);
    expect(dev).not.toHaveProperty("upgrade-insecure-requests");
  });
});
