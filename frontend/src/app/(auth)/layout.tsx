import Link from "next/link";
import type { ReactNode } from "react";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-gradient-to-b from-brand-50 via-slate-50 to-slate-100 px-4 py-10">
      <Link href="/" className="mb-6 flex items-center gap-3">
        <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-brand-600 text-white shadow-sm">
          <svg
            width="24"
            height="24"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3Z" />
          </svg>
        </span>
        <span>
          <span className="block text-lg font-bold tracking-tight text-slate-900">
            CyberCircle <span className="text-brand-700">2.0</span>
          </span>
          <span className="block text-xs text-slate-500">
            Spot the warning signs. Understand the risk. Stay safer online.
          </span>
        </span>
      </Link>
      <div className="w-full max-w-md">{children}</div>
      <p className="mt-6 max-w-md text-center text-xs leading-relaxed text-slate-500">
        Demonstration platform · Synthetic data only · Not a certified service
      </p>
    </div>
  );
}
