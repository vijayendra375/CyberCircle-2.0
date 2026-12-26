"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { academyApi, type LearnMapping } from "@/lib/academy-api";
import { useI18n } from "@/lib/i18n";

/**
 * "Learn from this scan" panel (feature 28 / A7). Shows the Academy
 * lessons matched to this scan's finding categories via the deterministic
 * mapping table. A panel failure never breaks the scan page.
 */
export function ScanLearnPanel({ scanId }: { scanId: number | string }) {
  const { t } = useI18n();
  const [mapping, setMapping] = useState<LearnMapping | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    academyApi
      .scanLearn(scanId, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setMapping(response);
        setFailed(false);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        setFailed(true);
      });
    return () => controller.abort();
  }, [scanId]);

  if (failed) {
    return <p className="text-sm text-slate-500">{t("academy.learnError")}</p>;
  }

  if (mapping === null) {
    return <p className="text-sm text-slate-500">{t("academy.learnLoading")}</p>;
  }

  return (
    <div className="space-y-3">
      {mapping.general ? (
        <p className="text-sm text-slate-600">{t("academy.learnGeneral")}</p>
      ) : (
        <p className="text-sm text-slate-600">{t("academy.learnFromScanNote")}</p>
      )}
      <ul className="space-y-2">
        {mapping.lessons.map((lesson) => (
          <li key={lesson.slug}>
            <Link
              href={`/academy/lessons/${lesson.slug}`}
              className="block rounded-lg border border-slate-200 bg-slate-50/60 p-3 transition-colors hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
            >
              <span className="text-sm font-semibold text-slate-900">
                {lesson.title}
              </span>
              <span className="mt-0.5 block text-xs text-slate-500">
                {lesson.module.replace(/_/g, " ")}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {mapping.quiz_topics.length > 0 ? (
        <p className="text-xs text-slate-500">
          {t("academy.learnQuizTopics", { topics: mapping.quiz_topics.join(", ") })}{" "}
          <Link
            href="/academy/quiz"
            className="font-semibold text-brand-700 hover:underline"
          >
            {t("academy.quizTitle")} →
          </Link>
        </p>
      ) : null}
    </div>
  );
}