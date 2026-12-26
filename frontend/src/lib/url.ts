/**
 * URL safety helpers.
 *
 * Any URL that arrives from an external or user-influenced source (for
 * example a threat-feed advisory link) must be validated BEFORE it is
 * rendered as a clickable link. This module keeps that check in one place
 * and unit-testable: only absolute http(s) URLs are considered safe.
 */

/**
 * Returns the URL when it is a safe absolute http(s) link, otherwise null.
 * Rejects javascript:, data:, vbscript:, blob:, file:, relative paths,
 * protocol-relative URLs and anything the URL parser cannot read.
 */
export function safeExternalUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  const trimmed = value.trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
    return trimmed;
  } catch {
    return null;
  }
}