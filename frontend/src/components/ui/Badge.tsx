import type { HTMLAttributes } from "react";

export type BadgeTone =
  | "neutral"
  | "brand"
  | "low"
  | "medium"
  | "high"
  | "critical"
  | "info";

const TONES: Record<BadgeTone, string> = {
  neutral: "bg-slate-100 text-slate-700 ring-slate-200",
  brand: "bg-brand-50 text-brand-700 ring-brand-200",
  info: "bg-sky-50 text-sky-700 ring-sky-200",
  low: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  medium: "bg-amber-50 text-amber-800 ring-amber-200",
  high: "bg-orange-50 text-orange-700 ring-orange-200",
  critical: "bg-red-50 text-red-700 ring-red-200",
};

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone;
  /**
   * Allow long text (for example user-derived cluster labels) to wrap on
   * narrow screens instead of forcing a single nowrap line that can push the
   * mobile viewport wider than the screen.
   */
  wrap?: boolean;
}

export function Badge({ tone = "neutral", className, wrap = false, children, ...rest }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 ${
        wrap ? "max-w-full whitespace-normal break-words text-left" : "whitespace-nowrap"
      } rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]}${
        className ? ` ${className}` : ""
      }`}
      {...rest}
    >
      {children}
    </span>
  );
}
