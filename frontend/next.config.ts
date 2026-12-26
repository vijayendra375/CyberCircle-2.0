import type { NextConfig } from "next";

/**
 * Security headers (M7 hardening; CSP moved to REPORT-ONLY by maintainer
 * decision — see docs/DECISIONS.md D-027).
 *
 * CSP notes (assessed against actual app requirements, Dec 2026):
 * - The app loads NO third-party resources (verified: no external fonts,
 *   scripts, images or API hosts in the source). Everything is self-hosted.
 * - `script-src`/`style-src` keep 'unsafe-inline' because Next.js App Router
 *   injects inline runtime scripts/styles and React Flow injects styles; a
 *   nonce-based policy requires middleware infrastructure and is deferred
 *   rather than shipped half-working (a broken CSP is worse than none).
 * - `connect-src` allows the default cross-origin dev API (localhost:8000 /
 *   127.0.0.1:8000). Deployments that serve the API same-origin via
 *   NEXT_PUBLIC_API_BASE_URL should tighten this to 'self' only.
 * - The policy is delivered REPORT-ONLY: violations are observable without
 *   risking a broken app. Flip to enforcing once a nonce-based policy (or a
 *   clean violation report) justifies it.
 * - `frame-ancestors 'none'` + X-Frame-Options DENY: the app is never framed.
 */
const contentSecurityPolicy = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  "connect-src 'self' http://localhost:8000 http://127.0.0.1:8000",
  "object-src 'none'",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy-Report-Only", value: contentSecurityPolicy },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), payment=()",
  },
];

const configuredApiBase = process.env.NEXT_PUBLIC_API_BASE_URL?.trim().replace(/\/+$/, "");
const apiProxyEnabled = process.env.NEXT_PUBLIC_API_PROXY === "true";
const vercelEnvironment = process.env.VERCEL_ENV?.toLowerCase();

// A preview must never silently proxy scans or authenticated requests to the
// production backend. Require an explicit, non-production preview API origin.
if (vercelEnvironment === "preview") {
  if (!apiProxyEnabled || !configuredApiBase) {
    throw new Error("Preview deployments require API proxying and a dedicated preview backend URL.");
  }
  const previewApiUrl = new URL(configuredApiBase);
  const previewApiHost = previewApiUrl.hostname.toLowerCase();
  if (previewApiUrl.protocol !== "https:") {
    throw new Error("Preview deployments require an HTTPS preview backend URL.");
  }
  if (previewApiHost === "cybercircle-backend.vercel.app") {
    throw new Error("Preview deployments must not connect to the production CyberCircle backend.");
  }
}

if (apiProxyEnabled && configuredApiBase) {
  const apiUrl = new URL(configuredApiBase);
  if (apiUrl.protocol !== "https:") {
    throw new Error("NEXT_PUBLIC_API_BASE_URL must use HTTPS when API proxying is enabled.");
  }
}

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    if (!apiProxyEnabled || !configuredApiBase) return [];
    return [
      {
        source: "/api/v1/:path*",
        destination: `${configuredApiBase}/:path*`,
      },
    ];
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;