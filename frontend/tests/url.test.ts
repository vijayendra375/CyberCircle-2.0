import { describe, expect, it } from "vitest";

import { safeExternalUrl } from "@/lib/url";

describe("safeExternalUrl", () => {
  it.each([
    ["https://example.invalid/advisory/1", "https://example.invalid/advisory/1"],
    ["http://example.org/path?x=1#y", "http://example.org/path?x=1#y"],
    ["HTTPS://EXAMPLE.ORG/", "HTTPS://EXAMPLE.ORG/"],
    ["  https://example.invalid/  ", "https://example.invalid/"],
  ])("accepts safe http(s) URL %s", (input, expected) => {
    expect(safeExternalUrl(input)).toBe(expected);
  });

  it.each([
    "javascript:alert(1)",
    "JaVaScRiPt:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "vbscript:msgbox(1)",
    "blob:https://example.invalid/abc",
    "file:///etc/passwd",
    "/relative/path",
    "//example.com/protocol-relative",
    "example.com/no-scheme",
    "",
    "   ",
    null,
    undefined,
  ])("rejects unsafe or invalid URL %s", (input) => {
    expect(safeExternalUrl(input)).toBeNull();
  });
});