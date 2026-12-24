"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Icon } from "@/components/layout/icons";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader } from "@/components/ui/Card";
import { Alert } from "@/components/ui/Alert";
import {
  academyApi,
  type AcademyLesson,
  type AcademyProgress,
} from "@/lib/academy-api";
import { errorMessage } from "@/lib/api";
import { difficultyLabel, groupLessonsByModule } from "@/lib/academy-view";
import { useI18n } from "@/lib/i18n";

/**
 * Cyber Academy index (Phase 4, A7). Lessons grouped by module with the
 * caller's progress; honest loading/empty/error states throughout.
 */

function StatusBadge({ status }: { status: AcademyLesson["status"] }) {
  const { t } = useI18n();
  if (status === "completed") {
    return <Badge tone="low">{t("academy.statusCompleted")}</Badge>;
  }
  if (status === "in_progress") {
    return <Badge tone="info">{t("academy.statusInProgress")}</Badge>;
  }
  return <Badge tone="neutral">{t("academy.statusNotStarted")}</Badge>;
}

export default function AcademyPage() {
  const { t } = useI18n();
  const [lessons, setLessons] = useState<AcademyLesson[] | null>(null);
  const [progress, setProgress] = useState<AcademyProgress | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      academyApi.lessons(controller.signal),
      academyApi.progress(controller.signal),
    ])
      .then(([lessonResponse, progressResponse]) => {
        if (controller.signal.aborted) return;
        setLessons(lessonResponse.lessons);
        setProgress(progressResponse);
        setError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        setError(errorMessage(error));
      });
    return () => controller.abort();
  }, [reloadKey]);

  if (error) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.title")}</h1>
        <Alert tone="error">{error}</Alert>
        <button
          type="button"
          onClick={() => setReloadKey((key) => key + 1)}
          className="text-sm font-semibold text-brand-700 hover:underline"
        >
          {t("academy.retry")}
        </button>
      </div>
    );
  }

  if (lessons === null) {
    // Loading skeleton: communicates structure while data loads (screen
    // readers get the labelled busy region instead of a bare spinner).
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.title")}</h1>
        <p className="sr-only" role="status">
          {t("academy.loading")}
        </p>
        <div className="grid gap-4 sm:grid-cols-2" aria-busy="true">
          {[0, 1, 2, 3].map((index) => (
            <div
              key={index}
              className="h-24 animate-pulse rounded-xl border border-slate-200 bg-slate-100"
            />
          ))}
        </div>
        <div className="space-y-2" aria-busy="true">
          {[0, 1].map((index) => (
            <div
              key={index}
              className="h-16 animate-pulse rounded-xl border border-slate-200 bg-slate-100"
            />
          ))}
        </div>
      </div>
    );
  }

  const groups = groupLessonsByModule(lessons);

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.title")}</h1>
        <p className="text-sm text-slate-600">{t("academy.subtitle")}</p>
      </header>

      <div className="grid gap-4 sm:grid-cols-2">
        <Card>
          <CardHeader title={t("academy.progressTitle")} />
          {progress ? (
            <div className="space-y-2 text-sm text-slate-700">
              <p>
                {t("academy.progressLine", {
                  completed: String(progress.lessons_completed),
                  total: String(progress.lessons_total),
                  percent: String(progress.percent),
                })}
              </p>
              <div
                className="h-2 w-full overflow-hidden rounded-full bg-slate-100"
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress.percent}
                aria-label={t("academy.progressTitle")}
              >
                <div
                  className="h-full rounded-full bg-brand-600"
                  style={{ width: `${progress.percent}%` }}
                />
              </div>
              <p className="text-xs text-slate-500">
                {progress.quiz_attempts} quiz attempts ·{" "}
                {progress.scenarios_completed} scenarios completed
              </p>
            </div>
          ) : (
            <p className="text-sm text-slate-500">{t("academy.loading")}</p>
          )}
        </Card>
        <Card>
          <CardHeader title={t("academy.reviewArea")} />
          {progress && progress.areas_to_review.length > 0 ? (
            <ul className="list-inside list-disc space-y-1 text-sm text-slate-700">
              {progress.areas_to_review.map((topic) => (
                <li key={topic}>{topic.replace(/_/g, " ")}</li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-500">{t("academy.reviewNone")}</p>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            <Link
              href="/academy/quiz"
              className="rounded-lg bg-brand-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-brand-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
            >
              {t("academy.quizTitle")}
            </Link>
            <Link
              href="/academy/scenarios"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
            >
              {t("academy.scenariosTitle")}
            </Link>
          </div>
        </Card>
      </div>

      {groups.length === 0 ? (
        <Card>
          <p className="text-sm text-slate-600">{t("academy.error")}</p>
        </Card>
      ) : (
        groups.map((group) => (
          <section key={group.module} aria-labelledby={`module-${group.module}`}>
            <h2
              id={`module-${group.module}`}
              className="mb-2 flex items-center gap-2 text-lg font-semibold text-slate-900"
            >
              <Icon name="academy" size={18} className="text-brand-700" />
              {group.label}
            </h2>
            <ul className="grid gap-3 sm:grid-cols-2">
              {group.lessons.map((lesson) => (
                <li key={lesson.slug}>
                  <Link
                    href={`/academy/lessons/${lesson.slug}`}
                    className="block rounded-xl border border-slate-200 bg-white p-4 transition-shadow hover:shadow-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-semibold text-slate-900">{lesson.title}</h3>
                      <StatusBadge status={lesson.status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {t("academy.difficulty")}: {difficultyLabel(lesson.difficulty)} ·{" "}
                      {t("academy.minutes", { minutes: String(lesson.duration_min) })}
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ))
      )}
    </div>
  );
}