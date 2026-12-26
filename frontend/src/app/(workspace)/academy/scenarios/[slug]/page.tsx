"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { PageLoading } from "@/components/ui/Feedback";
import {
  academyApi,
  type AcademyScenarioCheck,
  type AcademyScenarioDetail,
} from "@/lib/academy-api";
import { errorMessage } from "@/lib/api";
import { summarizeScenarioCheck } from "@/lib/academy-view";
import { useI18n } from "@/lib/i18n";

/**
 * Scenario challenge (A5 + A7). The learner marks warning-sign phrases and
 * picks a decision; the SERVER runs the real deterministic engine over the
 * scenario text and reports caught/missed evidence. Marked phrases are
 * sent once for checking and are never stored server-side.
 */

/** Split scenario text into markable sentences (deterministic). */
function splitPhrases(text: string): string[] {
  return text
    .split(/(?<=[.!?])\s+/)
    .map((part) => part.trim())
    .filter(Boolean);
}

export default function ScenarioDetailPage() {
  const { t } = useI18n();
  const params = useParams<{ slug: string }>();
  const rawSlug = params?.slug;
  const slug = Array.isArray(rawSlug) ? rawSlug[0] : rawSlug;

  const [scenario, setScenario] = useState<AcademyScenarioDetail | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [marked, setMarked] = useState<Set<string>>(new Set());
  const [decision, setDecision] = useState<number | null>(null);
  const [checking, setChecking] = useState(false);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [result, setResult] = useState<AcademyScenarioCheck | null>(null);
  const mountedRef = useRef(true);
  const checkingRef = useRef(false);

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
      .scenario(slug, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setScenario(response);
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

  const phrases = useMemo(
    () => (scenario ? splitPhrases(scenario.text) : []),
    [scenario],
  );

  function togglePhrase(phrase: string) {
    if (result !== null || checkingRef.current) return; // results are final for this attempt
    setMarked((current) => {
      const next = new Set(current);
      if (next.has(phrase)) next.delete(phrase);
      else next.add(phrase);
      return next;
    });
  }

  async function check() {
    if (!scenario || marked.size === 0 || checkingRef.current) return;
    checkingRef.current = true;
    setChecking(true);
    setCheckError(null);
    try {
      const response = await academyApi.checkScenario(
        scenario.slug,
        [...marked],
        decision,
      );
      if (!mountedRef.current) return;
      setResult(response);
    } catch (error) {
      if (!mountedRef.current) return;
      setCheckError(errorMessage(error));
    } finally {
      checkingRef.current = false;
      if (mountedRef.current) setChecking(false);
    }
  }

  function tryAnother() {
    setResult(null);
    setMarked(new Set());
    setDecision(null);
    setCheckError(null);
  }

  if (notFound) {
    return (
      <div className="space-y-4">
        <Alert tone="error">{t("notFound.body")}</Alert>
        <Link href="/academy/scenarios" className="text-sm font-semibold text-brand-700 hover:underline">
          {t("academy.scenariosTitle")}
        </Link>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-4">
        <Alert tone="error">{error}</Alert>
        <Link href="/academy/scenarios" className="text-sm font-semibold text-brand-700 hover:underline">
          {t("academy.scenariosTitle")}
        </Link>
      </div>
    );
  }

  if (!scenario) {
    return <PageLoading label={t("academy.loading")} />;
  }

  const summary = result ? summarizeScenarioCheck(result) : null;

  return (
    <div className="space-y-5">
      <nav aria-label={t("academy.backToAcademy")} className="text-sm">
        <Link
          href="/academy/scenarios"
          className="font-semibold text-brand-700 hover:underline"
        >
          ← {t("academy.scenariosTitle")}
        </Link>
      </nav>

      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-bold text-slate-900">{scenario.title}</h1>
          <Badge tone={scenario.kind === "suspicious" ? "high" : "low"}>
            {scenario.kind === "suspicious"
              ? t("academy.scenarioSuspicious")
              : t("academy.scenarioGenuine")}
          </Badge>
        </div>
        <p className="text-sm text-slate-600">{scenario.situation}</p>
      </header>

      <Card>
        <CardHeader title={t("academy.scenarioMessage")} />
        {/* Scenario text is displayed as plain data, never as a link. */}
        <p className="whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 font-mono text-sm text-slate-800">
          {scenario.text}
        </p>
      </Card>

      <Card>
        <CardHeader title={t("academy.scenarioMarking")} />
        <p className="mb-2 text-xs text-slate-500">{t("academy.scenarioMarkHint")}</p>
        <div className="flex flex-wrap gap-2" role="group" aria-label={t("academy.scenarioMarking")}>
          {phrases.map((phrase) => {
            const isMarked = marked.has(phrase);
            return (
              <button
                key={phrase}
                type="button"
                aria-pressed={isMarked}
                disabled={result !== null || checking}
                onClick={() => togglePhrase(phrase)}
                className={`rounded-lg border px-3 py-1.5 text-left text-sm transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 ${
                  isMarked
                    ? "border-brand-500 bg-brand-50 text-brand-900"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                } ${result !== null ? "cursor-default opacity-80" : ""}`}
              >
                {isMarked ? "✓ " : ""}
                {phrase}
              </button>
            );
          })}
        </div>
      </Card>

      <Card>
        <CardHeader title={scenario.decision.question} />
        <fieldset>
          <legend className="sr-only">{scenario.decision.question}</legend>
          <div className="space-y-2">
            {scenario.decision.options.map((option, index) => {
              const isSelected = decision === index;
              const isRevealed =
                result !== null && index === scenario.decision.correct_index;
              return (
                <label
                  key={index}
                  className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 text-sm ${
                    isRevealed
                      ? "border-emerald-400 bg-emerald-50"
                      : isSelected
                        ? "border-brand-500 bg-brand-50"
                        : "border-slate-200 bg-white hover:bg-slate-50"
                  } ${result !== null ? "cursor-default" : ""}`}
                >
                  <input
                    type="radio"
                    name="scenario-decision"
                    value={index}
                    checked={isSelected}
                    disabled={result !== null || checking}
                    onChange={() => setDecision(index)}
                    className="mt-0.5 h-4 w-4 accent-brand-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
                  />
                  <span className="min-w-0 flex-1 text-slate-800">{option}</span>
                  {isRevealed ? (
                    <span className="text-xs font-semibold text-emerald-700">✓</span>
                  ) : null}
                </label>
              );
            })}
          </div>
        </fieldset>
      </Card>

      <div className="flex flex-wrap gap-2">
        {result === null ? (
          <Button
            type="button"
            variant="primary"
            loading={checking}
            disabled={marked.size === 0 || checking}
            onClick={() => void check()}
          >
            {checking ? t("academy.scenarioChecking") : t("academy.scenarioCheck")}
          </Button>
        ) : (
          <Button type="button" variant="secondary" onClick={tryAnother}>
            {t("academy.scenarioTryAnother")}
          </Button>
        )}
      </div>
      {checkError ? <Alert tone="error">{checkError}</Alert> : null}

      {result && summary ? (
        <div aria-live="polite" className="space-y-4">
          <Card>
            <CardHeader title={t("academy.scenarioResults")} />
            <p className="text-sm text-slate-700">
              {t("academy.scenarioEngineLevel", {
                level: result.risk_level,
                score: String(result.risk_score),
              })}
            </p>

            {result.decision ? (
              <p
                className={`mt-2 text-sm font-semibold ${
                  result.decision.correct ? "text-emerald-700" : "text-amber-700"
                }`}
              >
                {result.decision.correct
                  ? `✓ ${t("academy.scenarioDecisionCorrect")}`
                  : `✗ ${t("academy.scenarioDecisionWrong")}`}{" "}
                <span className="font-normal text-slate-600">
                  {result.decision.rationale}
                </span>
              </p>
            ) : null}

            <div className="mt-3 grid gap-3 sm:grid-cols-3">
              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-emerald-700">
                  {t("academy.scenarioCaught")} ({summary.caughtCount})
                </h3>
                {result.caught.length > 0 ? (
                  <ul className="mt-1 list-inside list-disc space-y-1 text-xs text-slate-700">
                    {result.caught.map((phrase) => (
                      <li key={phrase}>{phrase}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 text-xs text-slate-500">{t("academy.scenarioNone")}</p>
                )}
              </section>
              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-amber-700">
                  {t("academy.scenarioMissed")} ({summary.missedCount})
                </h3>
                {result.missed.length > 0 ? (
                  <ul className="mt-1 list-inside list-disc space-y-1 text-xs text-slate-700">
                    {result.missed.map((missed) => (
                      <li key={missed.rule_id}>
                        <span className="font-medium">{missed.title}</span> — {missed.description}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 text-xs text-slate-500">{t("academy.scenarioNone")}</p>
                )}
              </section>
              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                  {t("academy.scenarioWrongFlags")} ({summary.wrongFlagCount})
                </h3>
                {result.wrong_flags.length > 0 ? (
                  <ul className="mt-1 list-inside list-disc space-y-1 text-xs text-slate-700">
                    {result.wrong_flags.map((phrase) => (
                      <li key={phrase}>{phrase}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 text-xs text-slate-500">{t("academy.scenarioNone")}</p>
                )}
              </section>
            </div>
          </Card>

          <Card>
            <CardHeader title={t("academy.scenarioNextSteps")} />
            <ul className="list-inside list-disc space-y-1 text-sm text-slate-700">
              {result.safe_next_steps.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ul>
            <h3 className="mt-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
              {t("academy.scenarioTeaching")}
            </h3>
            <p className="mt-1 text-sm leading-relaxed text-slate-700">
              {result.teaching_text}
            </p>
          </Card>
        </div>
      ) : null}
    </div>
  );
}