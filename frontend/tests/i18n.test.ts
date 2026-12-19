import { describe, expect, it } from "vitest";

import { dictionaries, en, hi, translate } from "@/lib/i18n";
import type { Language } from "@/lib/types";

describe("i18n dictionaries", () => {
  it("has the same keys in English and Hindi", () => {
    expect(Object.keys(hi).sort()).toEqual(Object.keys(en).sort());
  });

  it("has no empty strings", () => {
    for (const dictionary of [en, hi]) {
      for (const [key, value] of Object.entries(dictionary)) {
        expect(value.trim(), key).not.toBe("");
      }
    }
  });

  it("keeps the brand name untranslated in both languages", () => {
    expect(en["brand.name"]).toBe("CyberCircle");
    expect(hi["brand.name"]).toBe("CyberCircle");
  });

  it("registers both dictionaries", () => {
    expect(dictionaries.en).toBe(en);
    expect(dictionaries.hi).toBe(hi);
  });
});

describe("translate", () => {
  it("returns English strings", () => {
    expect(translate("en", "nav.dashboard")).toBe("Dashboard");
    expect(translate("en", "risk.critical")).toBe("Critical");
  });

  it("returns Hindi strings", () => {
    expect(translate("hi", "nav.dashboard")).toBe(hi["nav.dashboard"]);
    expect(translate("hi", "nav.dashboard")).not.toBe(en["nav.dashboard"]);
  });

  it("interpolates variables", () => {
    expect(translate("en", "dash.greeting", { name: "Asha" })).toBe("Hello, Asha");
    expect(translate("en", "dash.chart.count", { count: 3 })).toBe("3 scans");
    expect(translate("en", "scanDetail.findingsTitle", { count: 4 })).toBe("Findings (4)");
    expect(translate("hi", "dash.greeting", { name: "आशा" })).toBe("नमस्ते, आशा");
  });

  it("leaves placeholders without a matching variable intact", () => {
    expect(translate("en", "dash.greeting")).toContain("{name}");
    expect(translate("en", "dash.greeting", { other: "x" })).toContain("{name}");
  });

  it("falls back to English for an unknown language code", () => {
    expect(translate("xx" as Language, "nav.dashboard")).toBe("Dashboard");
  });
});
