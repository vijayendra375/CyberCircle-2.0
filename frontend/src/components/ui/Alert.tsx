import type { HTMLAttributes, ReactNode } from "react";

export type AlertTone = "error" | "success" | "info" | "warning";

const TONES: Record<AlertTone, string> = {
  error: "border-red-200 bg-red-50 text-red-800",
  success: "border-emerald-200 bg-emerald-50 text-emerald-800",
  info: "border-sky-200 bg-sky-50 text-sky-800",
  warning: "border-amber-200 bg-amber-50 text-amber-900",
};

interface AlertProps extends HTMLAttributes<HTMLDivElement> {
  tone?: AlertTone;
  children: ReactNode;
}

export function Alert({ tone = "info", className, children, ...rest }: AlertProps) {
  const role = tone === "error" ? "alert" : "status";
  return (
    <div
      role={role}
      className={`rounded-xl border px-4 py-3 text-sm ${TONES[tone]}${
        className ? ` ${className}` : ""
      }`}
      {...rest}
    >
      {children}
    </div>
  );
}
