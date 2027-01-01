import type { NextConfig } from "next";

/** Security headers not requiring per-request state. CSP is generated in proxy.ts. */
const securityHeaders = [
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