import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { AuthProvider } from "@/components/providers/AuthProvider";
import { I18nProvider } from "@/lib/i18n";

import "./globals.css";

// Nonce-based CSP requires request-time rendering so framework scripts receive
// the same per-request nonce that proxy.ts places in the response policy.
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: {
    default: "CyberCircle 2.0",
    template: "%s · CyberCircle 2.0",
  },
  description:
    "Spot the warning signs. Understand the risk. Stay safer online. A defensive, educational student digital-safety platform.",
  applicationName: "CyberCircle 2.0",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#1a68d8",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased">
        <I18nProvider>
          <AuthProvider>{children}</AuthProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
