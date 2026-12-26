import { describe, expect, it } from "vitest";

import {
  fileStamp,
  formatAccuracy,
  formatAverageScore,
  formatDate,
  formatDateTime,
  formatDayBucket,
  formatPercent,
  formatScore,
  parseDate,
} from "@/lib/format";

describe("formatDateTime / formatDate", () => {
  it("formats UTC dates deterministically", () => {
    expect(formatDateTime("2026-03-15T10:30:00Z")).toBe("15 Mar 2026, 10:30 UTC");
    expect(formatDateTime("2026-03-15T10:30:00+00:00")).toBe("15 Mar 2026, 10:30 UTC");
    expect(formatDate("2026-03-15T10:30:00Z")).toBe("15 Mar 2026");
  });

  it("returns an em dash for missing or invalid values", () => {
    expect(formatDateTime(null)).toBe("—");
    expect(formatDateTime(undefined)).toBe("—");
    expect(formatDateTime("not-a-date")).toBe("—");
    expect(formatDate("")).toBe("—");
    expect(parseDate("nope")).toBeNull();
  });
});

describe("formatDayBucket", () => {
  it("formats YYYY-MM-DD without timezone drift", () => {
    expect(formatDayBucket("2026-03-15")).toBe("15 Mar");
    expect(formatDayBucket("2026-12-01")).toBe("1 Dec");
  });

  it("passes malformed values through", () => {
    expect(formatDayBucket("March 15")).toBe("March 15");
  });
});

describe("number formatting", () => {
  it("formats percent and score values", () => {
    expect(formatPercent(0.42)).toBe("42%");
    expect(formatPercent(0)).toBe("0%");
    expect(formatPercent(1)).toBe("100%");
    expect(formatPercent(null)).toBe("—");
    expect(formatScore(70)).toBe("70");
    expect(formatScore(26.4)).toBe("26");
    expect(formatScore(null)).toBe("—");
  });

  it("formats averages without trailing zeros", () => {
    expect(formatAverageScore(46)).toBe("46");
    expect(formatAverageScore(45.5)).toBe("45.5");
    expect(formatAverageScore(null)).toBe("—");
  });

  it("formats quiz accuracy", () => {
    expect(formatAccuracy(66.7)).toBe("66.7%");
    expect(formatAccuracy(100)).toBe("100%");
    expect(formatAccuracy(null)).toBe("—");
  });

  it("produces a stable export filename stamp", () => {
    expect(fileStamp(new Date("2026-03-15T10:30:00Z"))).toBe("20260315-1030");
  });
});
