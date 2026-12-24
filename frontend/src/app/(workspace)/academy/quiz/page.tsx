"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { PageLoading } from "@/components/ui/Feedback";
import {
  academyApi,
  type AcademyQuizAnswer,
  type AcademyQuizQuestion,
  type AcademyQuizResponse,
} from "@/lib/academy-api";
import { errorMessage } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

/**
 * Practice quiz (A7 + A4). One question at a time; answers are graded by
 * the SERVER and the explanation is revealed only after submitting.
 * Feedback is announced via an aria-live region; colour is never the only
 * cue (correct/incorrect carry text + icon).
 */

interface SessionState {
  questions: AcademyQuizQuestion[];
  adaptive: boolean;
  rationale: string | null;
}

export default function QuizPage() {
  const { t } = useI18n();
  const [session, setSession] = useState<SessionState | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [position, setPosition] = useState(0);
  const [chosen, setChosen] = useState<number | null>(null);
  const [result, setResult] = useState<AcademyQuizAnswer | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [correctCount, setCorrectCount] = useState(0);
  const [finished, setFinished] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const mountedRef = useRef(true);
  const submittingRef = useRef(false);
  const attemptRef = useRef(0);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const loadSession = useCallback(() => {
    const controller = new AbortController();
    academyApi
      .quiz({ count: 5 }, controller.signal)
      .then((response: AcademyQuizResponse) => {
        if (controller.signal.aborted) return;
        setSession({
          questions: response.questions,
          adaptive: response.adaptive,
          rationale: response.selection?.rationale ?? null,
        });
        setLoadError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        setLoadError(errorMessage(error));
      });
    return () => controller.abort();
  }, []);

  useEffect(() => loadSession(), [loadSession, reloadKey]);

  function resetSession() {
    attemptRef.current += 1;
    submittingRef.current = false;
    setSubmitting(false);
    setPosition(0);
    setChosen(null);
    setResult(null);
    setSubmitError(null);
    setCorrectCount(0);
    setFinished(false);
    setSession(null);
    setReloadKey((key) => key + 1);
  }

  async function submitAnswer() {
    const question = session?.questions[position];
    if (!session || chosen === null || !question || submittingRef.current) return;
    submittingRef.current = true;
    const attempt = attemptRef.current;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const answer = await academyApi.answerQuiz(question.id, chosen);
      if (!mountedRef.current || attemptRef.current !== attempt) return;
      setResult(answer);
      if (answer.correct) setCorrectCount((count) => count + 1);
    } catch (error) {
      if (!mountedRef.current || attemptRef.current !== attempt) return;
      setSubmitError(errorMessage(error));
    } finally {
      submittingRef.current = false;
      if (mountedRef.current && attemptRef.current === attempt) setSubmitting(false);
    }
  }

  function next() {
    if (!session) return;
    attemptRef.current += 1;
    submittingRef.current = false;
    setSubmitting(false);
    if (position + 1 >= session.questions.length) {
      setFinished(true);
      return;
    }
    setPosition((current) => current + 1);
    setChosen(null);
    setResult(null);
    setSubmitError(null);
  }

  if (loadError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.quizTitle")}</h1>
        <Alert tone="error">{loadError}</Alert>
        <Button type="button" variant="secondary" onClick={resetSession}>
          {t("academy.retry")}
        </Button>
      </div>
    );
  }

  if (!session) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.quizTitle")}</h1>
        <PageLoading label={t("academy.quizLoading")} />
      </div>
    );
  }

  if (session.questions.length === 0) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.quizTitle")}</h1>
        <Card>
          <p className="text-sm text-slate-600">{t("academy.quizEmpty")}</p>
        </Card>
      </div>
    );
  }

  if (finished) {
    return (
      <div className="space-y-5">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.quizTitle")}</h1>
        <Card>
          <CardHeader title={t("academy.quizSummaryTitle")} />
          <p className="text-lg font-semibold text-slate-900" role="status">
            {t("academy.quizScore", {
              correct: String(correctCount),
              total: String(session.questions.length),
            })}
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button type="button" variant="primary" onClick={resetSession}>
              {t("academy.quizRestart")}
            </Button>
            <Link
              href="/academy"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
            >
              {t("academy.backToAcademy")}
            </Link>
          </div>
        </Card>
      </div>
    );
  }

  const question = session.questions[position];
  if (!question) {
    // Defensive: position drifted past the batch (e.g. concurrent reset).
    return (
      <Card>
        <p className="text-sm text-slate-600">{t("academy.quizEmpty")}</p>
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.quizTitle")}</h1>
        <p className="text-sm text-slate-600" role="status">
          {t("academy.quizPosition", {
            position: String(position + 1),
            total: String(session.questions.length),
          })}
        </p>
        {session.adaptive && session.rationale ? (
          <p className="text-xs text-slate-500">
            {t("academy.quizAdaptiveNote")} ({session.rationale})
          </p>
        ) : null}
      </header>

      <Card>
        <fieldset>
          <legend className="text-base font-semibold text-slate-900">
            {question.prompt}
          </legend>
          <p className="mt-1 text-xs text-slate-500">
            <Badge tone="neutral">{question.topic.replace(/_/g, " ")}</Badge>
          </p>
          <div className="mt-3 space-y-2">
            {question.options.map((option, index) => {
              const isSelected = chosen === index;
              const isRevealedCorrect =
                result !== null && index === result.correct_option;
              return (
                <label
                  key={index}
                  className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 text-sm transition-colors ${
                    isRevealedCorrect
                      ? "border-emerald-400 bg-emerald-50"
                      : isSelected
                        ? "border-brand-500 bg-brand-50"
                        : "border-slate-200 bg-white hover:bg-slate-50"
                  } ${result !== null ? "cursor-default" : ""}`}
                >
                  <input
                    type="radio"
                    name={`question-${question.id}`}
                    value={index}
                    checked={isSelected}
                    disabled={result !== null || submitting}
                    onChange={() => setChosen(index)}
                    className="mt-0.5 h-4 w-4 accent-brand-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
                  />
                  <span className="min-w-0 flex-1 text-slate-800">{option}</span>
                  {isRevealedCorrect ? (
                    <span className="text-xs font-semibold text-emerald-700">✓</span>
                  ) : null}
                </label>
              );
            })}
          </div>
        </fieldset>
      </Card>

      {/* Feedback + explanation: announced to screen readers, text-first. */}
      <div aria-live="polite" className="space-y-3">
        {result ? (
          <Card>
            <p
              className={`text-sm font-semibold ${
                result.correct ? "text-emerald-700" : "text-amber-700"
              }`}
            >
              {result.correct
                ? `✓ ${t("academy.quizCorrect")}`
                : `✗ ${t("academy.quizIncorrect")}`}
            </p>
            {!result.correct ? (
              <p className="mt-1 text-sm text-slate-700">
                {t("academy.quizCorrectAnswer", {
                  option: String(result.correct_option + 1),
                })}
              </p>
            ) : null}
            <h2 className="mt-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
              {t("academy.quizWhy")}
            </h2>
            <p className="mt-1 text-sm leading-relaxed text-slate-700">
              {result.explanation}
            </p>
          </Card>
        ) : null}
        {submitError ? <Alert tone="error">{submitError}</Alert> : null}
      </div>

      <div className="flex flex-wrap gap-2">
        {result === null ? (
          <Button
            type="button"
            variant="primary"
            loading={submitting}
            disabled={chosen === null || submitting}
            onClick={() => void submitAnswer()}
          >
            {t("academy.quizSubmit")}
          </Button>
        ) : (
          <Button type="button" variant="primary" onClick={next}>
            {position + 1 >= session.questions.length
              ? t("academy.quizFinish")
              : t("academy.quizNext")}
          </Button>
        )}
        <Link
          href="/academy"
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
        >
          {t("academy.backToAcademy")}
        </Link>
      </div>
    </div>
  );
}