"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { PageLoading } from "@/components/ui/Feedback";
import {
  academyApi,
  type AcademyLessonDetail,
} from "@/lib/academy-api";
import { errorMessage } from "@/lib/api";
import { difficultyLabel, lessonContentBlocks } from "@/lib/academy-view";
import { useI18n } from "@/lib/i18n";

/**
 * Lesson detail (A7). Content renders as plain-text heading/paragraph
 * blocks — never HTML. Progress buttons are real API calls with visible
 * state changes; loading/error/empty states are handled explicitly.
 */
export default function LessonDetailPage() {
  const { t } = useI18n();
  const params = useParams<{ slug: string }>();
  const rawSlug = params?.slug;
  const slug = Array.isArray(rawSlug) ? rawSlug[0] : rawSlug;

  const [lesson, setLesson] = useState<AcademyLessonDetail | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const mountedRef = useRef(true);
  const savingRef = useRef(false);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!slug) return;
    const controller = new AbortController();
    academyApi
      .lesson(slug, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setLesson(response);
        setNotFound(false);
        setError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        if (
          error &&
          typeof error === "object" &&
          "status" in error &&
          (error as { status: number }).status === 404
        ) {
          setNotFound(true);
        } else {
          setError(errorMessage(error));
        }
      });
    return () => controller.abort();
  }, [slug]);

  async function markStatus(status: "in_progress" | "completed") {
    if (!lesson || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setSaveError(null);
    try {
      const updated = await academyApi.markProgress(lesson.slug, status);
      if (!mountedRef.current) return;
      setLesson((current) => (current ? { ...current, status: updated.status } : current));
    } catch (error) {
      if (!mountedRef.current) return;
      setSaveError(errorMessage(error));
    } finally {
      savingRef.current = false;
      if (mountedRef.current) setSaving(false);
    }
  }

  if (notFound) {
    return (
      <div className="space-y-4">
        <Alert tone="error">{t("notFound.body")}</Alert>
        <Link href="/academy" className="text-sm font-semibold text-brand-700 hover:underline">
          {t("academy.backToAcademy")}
        </Link>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-4">
        <Alert tone="error">{error}</Alert>
        <Link href="/academy" className="text-sm font-semibold text-brand-700 hover:underline">
          {t("academy.backToAcademy")}
        </Link>
      </div>
    );
  }

  if (!lesson) {
    return <PageLoading label={t("academy.loading")} />;
  }

  const blocks = lessonContentBlocks(lesson.content);

  return (
    <div className="space-y-5">
      <nav aria-label={t("academy.backToAcademy")} className="text-sm">
        <Link href="/academy" className="font-semibold text-brand-700 hover:underline">
          ← {t("academy.backToAcademy")}
        </Link>
      </nav>

      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-bold text-slate-900">{lesson.title}</h1>
          {lesson.status === "completed" ? (
            <Badge tone="low">{t("academy.statusCompleted")}</Badge>
          ) : lesson.status === "in_progress" ? (
            <Badge tone="info">{t("academy.statusInProgress")}</Badge>
          ) : null}
        </div>
        <p className="text-xs text-slate-500">
          {t("academy.difficulty")}: {difficultyLabel(lesson.difficulty)} ·{" "}
          {t("academy.minutes", { minutes: String(lesson.duration_min) })}
        </p>
      </header>

      {lesson.objectives && lesson.objectives.length > 0 ? (
        <Card>
          <CardHeader title={t("academy.objectives")} />
          <ul className="list-inside list-disc space-y-1 text-sm text-slate-700">
            {lesson.objectives.map((objective) => (
              <li key={objective}>{objective}</li>
            ))}
          </ul>
        </Card>
      ) : null}

      <Card>
        <article className="space-y-3">
          {blocks.map((block, index) =>
            block.type === "heading" ? (
              <h2
                key={index}
                className="text-base font-semibold text-slate-900"
              >
                {block.text}
              </h2>
            ) : (
              <p key={index} className="text-sm leading-relaxed text-slate-700">
                {block.text}
              </p>
            ),
          )}
        </article>
      </Card>

      <div className="flex flex-wrap items-center gap-3">
        {lesson.status !== "completed" ? (
          <Button
            type="button"
            variant="primary"
            loading={saving}
            disabled={saving}
            onClick={() => void markStatus("completed")}
          >
            {t("academy.markComplete")}
          </Button>
        ) : null}
        {lesson.status === "not_started" ? (
          <Button
            type="button"
            variant="secondary"
            loading={saving}
            disabled={saving}
            onClick={() => void markStatus("in_progress")}
          >
            {t("academy.markInProgress")}
          </Button>
        ) : null}
        <Link
          href="/academy/quiz"
          className="text-sm font-semibold text-brand-700 hover:underline"
        >
          {t("academy.quizTitle")} →
        </Link>
      </div>
      {saveError ? <Alert tone="error">{saveError}</Alert> : null}
    </div>
  );
}