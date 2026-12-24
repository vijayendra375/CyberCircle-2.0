import { describe, expect, it } from "vitest";

import type { AcademyLesson } from "@/lib/academy-api";
import {
  difficultyLabel,
  formatAccuracy,
  groupLessonsByModule,
  lessonContentBlocks,
  moduleLabel,
  summarizeScenarioCheck,
} from "@/lib/academy-view";

function lesson(slug: string, module: string): AcademyLesson {
  return {
    slug,
    title: slug,
    module,
    difficulty: 1,
    duration_min: 5,
    objectives: null,
    status: "not_started",
  };
}

describe("groupLessonsByModule", () => {
  it("groups deterministically by module then slug", () => {
    const groups = groupLessonsByModule([
      lesson("impersonation-en", "impersonation"),
      lesson("shortened-links-en", "shortened_links"),
      lesson("password-safety-en", "password_safety"),
      lesson("lookalike-homograph-domains-en", "lookalike_domains"),
    ]);
    expect(groups.map((group) => group.module)).toEqual([
      "impersonation",
      "lookalike_domains",
      "password_safety",
      "shortened_links",
    ]);
  });

  it("keeps lessons of one module together, slug-sorted", () => {
    const groups = groupLessonsByModule([
      lesson("b-en", "scenario"),
      lesson("a-en", "scenario"),
    ]);
    expect(groups).toHaveLength(1);
    const [group] = groups;
    expect(group?.lessons.map((l) => l.slug)).toEqual(["a-en", "b-en"]);
  });

  it("handles an empty library", () => {
    expect(groupLessonsByModule([])).toEqual([]);
  });
});

describe("moduleLabel", () => {
  it("maps known modules to friendly labels", () => {
    expect(moduleLabel("suspicious_messages")).toBe("Spotting urgency and pressure");
    expect(moduleLabel("lookalike_domains")).toBe(
      "Lookalike and homograph domains",
    );
  });

  it("falls back to a readable form for unknown modules", () => {
    expect(moduleLabel("some_future_module")).toBe("some future module");
  });
});

describe("lessonContentBlocks", () => {
  it("splits headings and paragraphs as plain-text blocks", () => {
    const blocks = lessonContentBlocks(
      "## What is this?\n\nA paragraph one.\nStill paragraph one.\n\n## Next\n\nParagraph two.",
    );
    expect(blocks).toEqual([
      { type: "heading", text: "What is this?" },
      { type: "paragraph", text: "A paragraph one. Still paragraph one." },
      { type: "heading", text: "Next" },
      { type: "paragraph", text: "Paragraph two." },
    ]);
  });

  it("never produces HTML — tags stay literal text", () => {
    const blocks = lessonContentBlocks("## Title\n\n<script>alert(1)</script> stays text.");
    const [heading, paragraph] = blocks;
    expect(heading).toEqual({ type: "heading", text: "Title" });
    expect(paragraph).toEqual({
      type: "paragraph",
      text: "<script>alert(1)</script> stays text.",
    });
  });

  it("handles empty content", () => {
    expect(lessonContentBlocks("   \n\n  ")).toEqual([]);
  });
});

describe("small helpers", () => {
  it("labels difficulty bands", () => {
    expect(difficultyLabel(1)).toBe("Basics");
    expect(difficultyLabel(2)).toBe("Intermediate");
    expect(difficultyLabel(3)).toBe("Advanced");
  });

  it("formats accuracy as a whole percent", () => {
    expect(formatAccuracy(0.667)).toBe("67%");
    expect(formatAccuracy(0)).toBe("0%");
  });

  it("summarises a scenario check", () => {
    const summary = summarizeScenarioCheck({
      findings: [{}, {}],
      caught: ["a", "b", "c"],
      missed: [{}],
      wrong_flags: ["d"],
    });
    expect(summary).toEqual({
      findingsCount: 2,
      caughtCount: 3,
      missedCount: 1,
      wrongFlagCount: 1,
    });
  });
});