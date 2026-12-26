/**
 * Small formatting helpers shared by pages and components.
 * Dates from the API are ISO-8601 UTC strings; formatting is done in UTC so
 * server and browser render the same text during hydration.
 */

export function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

/** Example: "15 Mar 2026, 10:30 UTC". */
export function formatDateTime(value: string | null | undefined): string {
  const date = parseDate(value);
  if (!date) return "—";
  const months = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
  ];
  const month = months[date.getUTCMonth()] ?? "";
  return `${date.getUTCDate()} ${month} ${date.getUTCFullYear()}, ${pad(
    date.getUTCHours(),
  )}:${pad(date.getUTCMinutes())} UTC`;
}

/** Example: "15 Mar 2026". */
export function formatDate(value: string | null | undefined): string {
  const date = parseDate(value);
  if (!date) return "—";
  const months = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
  ];
  return `${date.getUTCDate()} ${months[date.getUTCMonth()] ?? ""} ${date.getUTCFullYear()}`;
}

/**
 * Formats a YYYY-MM-DD day bucket without timezone conversion.
 * Example: "2026-03-15" → "15 Mar".
 */
export function formatDayBucket(day: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  if (!match) return day;
  const months = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
  ];
  const monthIndex = Number(match[2]) - 1;
  const dayNumber = Number(match[3]);
  return `${dayNumber} ${months[monthIndex] ?? ""}`;
}

/**
 * Formats a 0..1 confidence as a whole percentage ("42%").
 * Returns "—" for null/undefined/non-finite input.
 */
export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${Math.round(value * 100)}%`;
}

/** Formats a risk score integer ("70") or "—" when absent. */
export function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return String(Math.round(value));
}

/** Rounds an average score for display ("46" or "45.5"). */
export function formatAverageScore(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

/** Formats quiz accuracy percentage ("66.7%" or "—"). */
export function formatAccuracy(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${Number.isInteger(value) ? value : value.toFixed(1)}%`;
}

/** Safe filename timestamp for exports: "20260315-1030". */
export function fileStamp(value: Date = new Date()): string {
  return `${value.getUTCFullYear()}${pad(value.getUTCMonth() + 1)}${pad(
    value.getUTCDate(),
  )}-${pad(value.getUTCHours())}${pad(value.getUTCMinutes())}`;
}
