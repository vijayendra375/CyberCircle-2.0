/**
 * Pure view helpers for the Academy pages (testable without React).
 *
 * Lesson content is rendered as plain-text blocks — headings and
 * paragraphs — never as HTML (no dangerouslySetInnerHTML anywhere).
 */

import type { AcademyLesson } from "@/lib/academy-api";

export interface LessonModuleGroup {
  module: string;
  label: string;
  lessons: AcademyLesson[];
}

const MODULE_LABELS: Record<string, string> = {
  suspicious_messages: "Spotting urgency and pressure",
  password_safety: "Credentials and OTP requests",
  payment_pressure: "Payment pressure and fake prizes",
  impersonation: "Impersonation and identity deception",
  suspicious_links: "Understanding links",
  lookalike_domains: "Lookalike and homograph domains",
  shortened_links: "Shortened links",
  digital_privacy: "Digital privacy",
  responsible_reporting: "What to do next",
  scenario: "Scenario challenges",
};

export function moduleLabel(module: string): string {
  return MODULE_LABELS[module] ?? module.replace(/_/g, " ");
}

/** Group lessons by module, deterministic order (module name, then slug). */
export function groupLessonsByModule(lessons: AcademyLesson[]): LessonModuleGroup[] {
  const groups = new Map<string, AcademyLesson[]>();
  for (const lesson of lessons) {
    const bucket = groups.get(lesson.module);
    if (bucket) bucket.push(lesson);
    else groups.set(lesson.module, [lesson]);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([module, moduleLessons]) => ({
      module,
      label: moduleLabel(module),
      lessons: [...moduleLessons].sort((a, b) => a.slug.localeCompare(b.slug)),
    }));
}

export type ContentBlock =
  | { type: "heading"; text: string }
  | { type: "paragraph"; text: string };

/**
 * Split lesson content into plain-text blocks. "## Heading" lines become
 * headings; blank-line-separated runs become paragraphs. Anything else is
 * preserved verbatim as a paragraph — consumers render text only.
 */
export function lessonContentBlocks(content: string): ContentBlock[] {
  const blocks: ContentBlock[] = [];
  const paragraphs = content.split(/\n{2,}/);
  for (const paragraph of paragraphs) {
    const trimmed = paragraph.trim();
    if (!trimmed) continue;
    const lines = trimmed.split("\n");
    const firstLine = lines[0] ?? "";
    if (lines.length === 1 && firstLine.startsWith("## ")) {
      blocks.push({ type: "heading", text: firstLine.slice(3).trim() });
      continue;
    }
    blocks.push({ type: "paragraph", text: trimmed.replace(/\n/g, " ") });
  }
  return blocks;
}

/** Deterministic difficulty label for badges. */
export function difficultyLabel(difficulty: number): string {
  if (difficulty <= 1) return "Basics";
  if (difficulty === 2) return "Intermediate";
  return "Advanced";
}

export function formatAccuracy(accuracy: number): string {
  return `${Math.round(accuracy * 100)}%`;
}

/** Counts summarising a scenario check result (for aria-live feedback). */
export function summarizeScenarioCheck(check: {
  findings: unknown[];
  caught: string[];
  missed: unknown[];
  wrong_flags: string[];
}): {
  findingsCount: number;
  caughtCount: number;
  missedCount: number;
  wrongFlagCount: number;
} {
  return {
    findingsCount: check.findings.length,
    caughtCount: check.caught.length,
    missedCount: check.missed.length,
    wrongFlagCount: check.wrong_flags.length,
  };
}