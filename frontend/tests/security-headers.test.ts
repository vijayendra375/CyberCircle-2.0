/**
 * Unit tests: frontend security headers (H3, D-027).
 *
 * next.config.ts must serve the documented headers on every route, with the
 * Content-Security-Policy delivered REPORT-ONLY (never enforcing) until a
 * nonce-based policy exists. These tests lock that contract; they verify the
 * config object itself, not Next.js's runtime behaviour.
 */
import { describe, expect, it } from "vitest";

import nextConfig from "../next.config";

type HeaderPair = { key: string; value: string };
type RouteBlock = { source: string; headers: HeaderPair[] };

async function routeBlocks(): Promise<RouteBlock[]> {
  // The config declares exactly one catch-all block ("/:path*").
  const headersFn = nextConfig.headers;
  if (!headersFn) {
    throw new Error("next.config.ts must define headers()");
  }
  const result = (await headersFn()) as unknown as RouteBlock[];
  expect(result).toHaveLength(1);
  expect(result[0]?.source).toBe("/:path*");
  return result;
}

function headerValue(blocks: RouteBlock[], key: string): string | undefined {
  return blocks[0]?.headers.find((h) => h.key === key)?.value;
}

describe("frontend security headers (next.config.ts)", () => {
  it("serves nosniff, frame DENY, referrer policy and permissions policy", async () => {
    const blocks = await routeBlocks();
    expect(headerValue(blocks, "X-Content-Type-Options")).toBe("nosniff");
    expect(headerValue(blocks, "X-Frame-Options")).toBe("DENY");
    expect(headerValue(blocks, "Referrer-Policy")).toBe(
      "strict-origin-when-cross-origin",
    );
    const permissions = headerValue(blocks, "Permissions-Policy") ?? "";
    expect(permissions).toContain("camera=()");
    expect(permissions).toContain("microphone=()");
    expect(permissions).toContain("geolocation=()");
  });

  it("delivers the CSP report-only and never enforcing (D-027)", async () => {
    const blocks = await routeBlocks();
    const keys = (blocks[0]?.headers ?? []).map((h) => h.key);
    expect(keys).toContain("Content-Security-Policy-Report-Only");
    expect(keys).not.toContain("Content-Security-Policy");

    const csp =
      headerValue(blocks, "Content-Security-Policy-Report-Only") ?? "";
    expect(csp).toContain("default-src 'self'");
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("object-src 'none'");
    expect(csp).toContain("base-uri 'self'");
    expect(csp).toContain("form-action 'self'");
  });

  it("removes the powered-by header", () => {
    expect(nextConfig.poweredByHeader).toBe(false);
  });
});
