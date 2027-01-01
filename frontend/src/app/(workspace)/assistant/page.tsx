"use client";

import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Feedback";
import { errorMessage } from "@/lib/api";
import {
  isAssistantStatus,
  safetyAssistantApi,
  type AssistantTopic,
  type SafetyAssistantResult,
} from "@/lib/safety-assistant-api";
import { ASSISTANT_TOPICS } from "@/lib/safety-assistant-api";
import { useI18n, type TranslationKey } from "@/lib/i18n";

/**
 * CyberCircle Safety Assistant (feature 40).
 *
 * A user-initiated educational Q&A surface. The backend is the sole source
 * of answers (POST /safety-assistant/ask, session + CSRF); this page never
 * calls an AI provider directly and never fabricates a response.
 *
 * Honesty rules implemented here:
 * - status "ok"        → labelled "AI-assisted guidance".
 * - status "unavailable"/"error" → the honest backend message is shown AND
 *   the returned deterministic guidance is explicitly labelled as
 *   CyberCircle-written general guidance, never as an AI answer.
 * - unknown/invalid status or malformed response → an error state, never a
 *   fake success.
 * - The conversation lives only in this component's state: nothing is
 *   persisted, and leaving the page clears it.
 */

const MAX_QUESTION_CHARS = 1000;

type QuestionState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "result"; result: SafetyAssistantResult }
  | { kind: "error"; text: string };

export default function AssistantPage() {
  const { t } = useI18n();
  const [question, setQuestion] = useState("");
  const [topic, setTopic] = useState<AssistantTopic | "">("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [state, setState] = useState<QuestionState>({ kind: "idle" });

  const mountedRef = useRef(true);
  const submittingRef = useRef(false);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      controllerRef.current?.abort();
    };
  }, []);

  const busy = state.kind === "loading";

  async function send() {
    if (submittingRef.current) return;
    const trimmed = question.trim();
    if (!trimmed) {
      setFieldError(t("assistant.emptyError"));
      return;
    }
    if (trimmed.length > MAX_QUESTION_CHARS) {
      setFieldError(t("assistant.tooLongError"));
      return;
    }

    setFieldError(null);
    submittingRef.current = true;
    // A new question supersedes any in-flight request; stale results are
    // discarded by the abort + controller-identity guards below.
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    setState({ kind: "loading" });

    try {
      const result = await safetyAssistantApi.ask(
        { question: trimmed, topic: topic || null },
        controller.signal,
      );
      if (!mountedRef.current || controller.signal.aborted) return;
      // Defensive shape validation: an unexpected body is an error state,
      // never a fabricated success.
      if (
        typeof result?.answer !== "string" ||
        typeof result?.message !== "string" ||
        !isAssistantStatus(result.status)
      ) {
        setState({ kind: "error", text: t("assistant.unknownStatus") });
        return;
      }
      setState({ kind: "result", result });
    } catch (error) {
      if (!mountedRef.current || controller.signal.aborted) return;
      if (error instanceof Error && error.name === "AbortError") return;
      // ApiError messages are already sanitized by the client layer.
      setState({ kind: "error", text: errorMessage(error) });
    } finally {
      // An aborted older request must not clear the in-flight flag for a
      // newer request started after the conversation was cleared.
      if (controllerRef.current === controller) {
        controllerRef.current = null;
        submittingRef.current = false;
      }
    }
  }

  function clearConversation() {
    controllerRef.current?.abort();
    controllerRef.current = null;
    submittingRef.current = false;
    setQuestion("");
    setTopic("");
    setFieldError(null);
    setState({ kind: "idle" });
  }

  const result = state.kind === "result" ? state.result : null;
  const showError =
    result !== null && (result.status === "unavailable" || result.status === "error");
  const showFallbackGuidance =
    result !== null &&
    result.status !== "ok" &&
    result.answer.trim().length > 0;

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
          {t("assistant.title")}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{t("assistant.subtitle")}</p>
      </header>

      <Card>
        <CardHeader title={t("assistant.privacyTitle")} />
        <p className="text-sm leading-relaxed text-slate-600">
          {t("assistant.privacyBody")}
        </p>
      </Card>

      <Card>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void send();
          }}
          className="space-y-4"
          noValidate
        >
          <div className="flex flex-col gap-1.5">
            <label htmlFor="assistant-topic" className="text-sm font-medium text-slate-800">
              {t("assistant.topicLabel")}
            </label>
            <select
              id="assistant-topic"
              value={topic}
              disabled={busy}
              onChange={(event) => setTopic(event.target.value as AssistantTopic | "")}
              className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-brand-500 focus:outline-2 focus:outline-offset-1 focus:outline-brand-500 disabled:opacity-60"
            >
              <option value="">{t("assistant.topicAuto")}</option>
              {ASSISTANT_TOPICS.map((option) => (
                <option key={option} value={option}>
                  {t(`assistant.topic.${option}` as TranslationKey)}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="assistant-question" className="block text-sm font-medium text-slate-800">
              {t("assistant.questionLabel")}
            </label>
            <textarea
              id="assistant-question"
              value={question}
              rows={5}
              maxLength={MAX_QUESTION_CHARS}
              disabled={busy}
              aria-invalid={fieldError ? true : undefined}
              aria-describedby={
                fieldError ? "assistant-question-error" : "assistant-question-hint"
              }
              onChange={(event) => {
                setQuestion(event.target.value);
                if (fieldError) setFieldError(null);
              }}
              placeholder={t("assistant.questionPlaceholder")}
              className="block w-full resize-y rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm placeholder:text-slate-500 focus:border-brand-500 focus:outline-2 focus:outline-offset-1 focus:outline-brand-500 disabled:opacity-60"
            />
            <div className="flex items-center justify-between gap-3 text-xs">
              {fieldError ? (
                <p id="assistant-question-error" role="alert" className="font-medium text-red-700">
                  {fieldError}
                </p>
              ) : (
                <p id="assistant-question-hint" className="text-slate-500">
                  {t("assistant.uncertainty")}
                </p>
              )}
              <span className="shrink-0 text-slate-500">
                {MAX_QUESTION_CHARS - question.length}{" "}
                {t("assistant.charsRemaining")}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" variant="primary" loading={busy} disabled={busy}>
              {busy ? t("assistant.sending") : t("assistant.send")}
            </Button>
            {/* Clearing is allowed while a request is in flight: it aborts
                the request and discards its result (leave/clear control). */}
            <Button type="button" variant="secondary" onClick={clearConversation}>
              {t("assistant.clear")}
            </Button>
          </div>
        </form>
      </Card>

      {/* Answer area: announced politely; honest states only. */}
      <div aria-live="polite" className="space-y-4">
        {state.kind === "loading" ? (
          <Card>
            <Spinner label={t("assistant.sending")} />
          </Card>
        ) : null}

        {state.kind === "error" ? (
          <Card className="space-y-3">
            <Alert tone="error">{state.text}</Alert>
            <Button type="button" variant="secondary" onClick={() => void send()}>
              {t("assistant.tryAgain")}
            </Button>
          </Card>
        ) : null}

        {result && result.status === "ok" ? (
          <Card className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="info">{t("assistant.statusOk")}</Badge>
              {result.topic ? (
                <Badge tone="neutral">
                  {t(`assistant.topic.${result.topic}` as TranslationKey)}
                </Badge>
              ) : null}
            </div>
            <p className="text-sm text-slate-600">{result.message}</p>
            <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-800">
              {result.answer}
            </p>
            <p className="text-xs text-slate-500">{t("assistant.uncertainty")}</p>
          </Card>
        ) : null}

        {result && showError ? (
          <Card className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={result.status === "unavailable" ? "medium" : "critical"}>
                {result.status === "unavailable"
                  ? t("assistant.statusUnavailable")
                  : t("assistant.statusError")}
              </Badge>
              {result.topic ? (
                <Badge tone="neutral">
                  {t(`assistant.topic.${result.topic}` as TranslationKey)}
                </Badge>
              ) : null}
            </div>
            {/* The backend message is the honest record of what happened —
                never presented as a successful AI answer. */}
            <Alert tone={result.status === "unavailable" ? "info" : "error"}>
              {result.message}
            </Alert>
            {showFallbackGuidance ? (
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {t("assistant.fallbackNote")}
                </p>
                <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-800">
                  {result.answer}
                </p>
              </div>
            ) : null}
            <Button type="button" variant="secondary" onClick={() => void send()}>
              {t("assistant.tryAgain")}
            </Button>
          </Card>
        ) : null}
      </div>
    </div>
  );
}