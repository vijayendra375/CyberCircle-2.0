import { NextRequest, NextResponse } from "next/server";

/**
 * Enforced nonce-based CSP. Next.js 16 Proxy runs before rendering, allowing
 * Next.js to read the request CSP and attach its nonce to framework scripts.
 * Each HTML request receives a fresh nonce; no static nonce is reused.
 */
export function proxy(request: NextRequest) {
  const nonce = btoa(crypto.randomUUID());
  const isDevelopment = process.env.NODE_ENV === "development";
  const apiProxyEnabled = process.env.NEXT_PUBLIC_API_PROXY === "true";
  const configuredApiBase = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  const connectOrigins = new Set<string>();

  // Same-origin API rewrites need no extra CSP origin. If the browser calls a
  // separately hosted API directly, explicitly allow only its parsed origin.
  if (!apiProxyEnabled && configuredApiBase) {
    try {
      const apiUrl = new URL(configuredApiBase);
      if (apiUrl.protocol === "https:" || (isDevelopment && apiUrl.protocol === "http:")) {
        connectOrigins.add(apiUrl.origin);
      }
    } catch {
      // An invalid public API URL must not broaden the policy.
    }
  }
  if (isDevelopment) {
    connectOrigins.add("http://localhost:8000");
    connectOrigins.add("http://127.0.0.1:8000");
  }
  // Production-build E2E runs deliberately call an isolated loopback API.
  // Keep this exception behind the explicit test-server flag and accept only
  // loopback HTTP origins; never broaden CSP for deployed environments.
  if (process.env.E2E_USE_PRODUCTION_SERVER === "true" && configuredApiBase) {
    try {
      const testApiUrl = new URL(configuredApiBase);
      if (
        testApiUrl.protocol === "http:" &&
        ["localhost", "127.0.0.1", "[::1]"].includes(testApiUrl.hostname)
      ) {
        connectOrigins.add(testApiUrl.origin);
      }
    } catch {
      // Invalid test API configuration must not broaden the policy.
    }
  }

  const connectSrc = ["'self'", ...connectOrigins].join(" ");

  const directives = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDevelopment ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' 'nonce-${nonce}'`,
    // React Flow uses style attributes for positioning; script execution
    // remains nonce-only and style elements still require the request nonce.
    "style-src-attr 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    `connect-src ${connectSrc}`,
    "object-src 'none'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
  ];
  if (!isDevelopment) directives.push("upgrade-insecure-requests");

  const policy = directives.join("; ");
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", policy);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

export const config = {
  matcher: [
    {
      source: "/((?!api|_next/static|_next/image|favicon.ico).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
