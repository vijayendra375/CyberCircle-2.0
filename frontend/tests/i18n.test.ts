import { describe, expect, it } from "vitest";

import { en, translate, type TranslationKey } from "@/lib/i18n";

describe("English-only dictionary (D-024)", () => {
  it("has no empty strings", () => {
    for (const [key, value] of Object.entries(en)) {
      expect(String(value).trim(), key).not.toBe("");
    }
  });

  it("keeps the brand name", () => {
    expect(en["brand.name"]).toBe("CyberCircle");
  });

  it("contains no Hindi (Devanagari) content", () => {
    // The product is English-only: no Devanagari characters may remain in the
    // active dictionary (historical DB records are not part of this file).
    const devanagari = /[\u0900-\u097F]/;
    for (const [key, value] of Object.entries(en)) {
      expect(devanagari.test(String(value)), key).toBe(false);
      expect(devanagari.test(key), key).toBe(false);
    }
  });

  it("covers every key the scanner pages need (category + evidence labels)", () => {
    const required: TranslationKey[] = [
      "category.impersonation",
      "category.urgency",
      "category.credential_request",
      "category.payment_pressure",
      "category.context",
      "category.url_structure",
      "category.lookalike_domain",
      "category.homograph",
      "category.shortener",
      "category.reputation",
      "category.other",
      "evidence.direct_observation",
      "evidence.heuristic_indicator",
      "evidence.contradictory_evidence",
      "risk.low",
      "risk.critical",
    ];
    for (const key of required) {
      expect(en[key], key).toBeTruthy();
    }
  });
});

describe("translate (English-only)", () => {
  it("returns English strings", () => {
    expect(translate("nav.dashboard")).toBe("Dashboard");
    expect(translate("risk.critical")).toBe("Critical");
  });

  it("interpolates variables", () => {
    expect(translate("dash.greeting", { name: "Asha" })).toBe("Hello, Asha");
    expect(translate("dash.chart.count", { count: 3 })).toBe("3 scans");
    expect(translate("scanDetail.findingsTitle", { count: 4 })).toBe("Findings (4)");
  });

  it("leaves placeholders without a matching variable intact", () => {
    expect(translate("dash.greeting")).toContain("{name}");
    expect(translate("dash.greeting", { other: "x" })).toContain("{name}");
  });
});