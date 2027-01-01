"use client";

import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type RefObject,
} from "react";

import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { KindBadge, RiskBadge, SeverityBadge } from "@/components/ui/Badges";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Icon } from "@/components/layout/icons";
import { PipelineStages } from "@/components/scan/PipelineStages";
import { api, errorMessage } from "@/lib/api";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import type {
  CompareIndicator,
  CompareResponse,
  CompareSide,
  FindingCategory,
} from "@/lib/types";

const MAX_CHARS_MESSAGE = 10_000;
const MAX_CHARS_URL = 2048;

type CompareMode = "message" | "url";

function formatCategory(category: FindingCategory): TranslationKey {
  return `category.${category}` as TranslationKey;
}

function formatEvidenceClass(evidenceClass: CompareSide["evidences"][number]["evidence_class"]): TranslationKey {
  return `evidence.${evidenceClass}` as TranslationKey;
}

/** One comparison side: assessment, content preview, findings + evidence. */
function SideCard({
  side,
  label,
  titleKey,
}: {
  side: CompareSide;
  label: string;
  titleKey: TranslationKey;
}) {
  const { t } = useI18n();
  const risky = side.risk_level === "high" || side.risk_level === "critical";
  return (
    <Card className={risky ? "border-l-4 border-l-red-500" : "border-l-4 border-l-brand-500"}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold text-slate-900">
          {label} · {t(titleKey)}
        </h3>
        <div className="flex items-center gap-2">
          <KindBadge kind={side.kind} />
          <RiskBadge level={side.risk_level} />
        </div>
      </div>

      <dl className="mb-4 grid grid-cols-3 gap-3 text-center">
        <div className="rounded-lg bg-slate-50 p-3">
          <dt className="text-xs font-medium text-slate-500">{t("scan.message.riskScore")}</dt>
          <dd className="mt-1 text-2xl font-bold text-slate-900" data-compare-score={side.risk_score}>
            {side.risk_score}
            <span className="text-xs font-medium text-slate-500"> /100</span>
          </dd>
        </div>
        <div className="rounded-lg bg-slate-50 p-3">
          <dt className="text-xs font-medium text-slate-500">{t("scan.message.riskLevel")}</dt>
          <dd className="mt-1 text-2xl font-bold capitalize text-slate-900">
            {t(`risk.${side.risk_level}` as TranslationKey)}
          </dd>
        </div>
        <div className="rounded-lg bg-slate-50 p-3">
          <dt className="text-xs font-medium text-slate-500">{t("scan.message.confidence")}</dt>
          <dd className="mt-1 text-2xl font-bold text-slate-900">
            {Math.round(side.confidence * 100)}%
          </dd>
        </div>
      </dl>

      {/* Submitted content — rendered as escaped text, never as a link. */}
      <div className="mb-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
        <p className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">
          {t("scan.message.analyzedText")}
        </p>
        {side.kind === "message" ? (
          <pre className="max-h-40 overflow-y-auto whitespace-pre-wrap break-words font-mono text-sm text-slate-800">
            {side.content}
          </pre>
        ) : (
          <div className="space-y-1 text-sm">
            <p className="break-all font-mono text-slate-800">{side.url_raw}</p>
            {side.domain ? (
              <p className="text-xs text-slate-500">
                {t("scan.url.domain")}: <span className="font-mono">{side.domain}</span>
                {side.is_punycode ? (
                  <span className="ml-2">
                    <Badge tone="info">{t("scan.url.idnDetected")}</Badge>
                  </span>
                ) : null}
              </p>
            ) : null}
          </div>
        )}
      </div>

      <div className="mb-4 rounded-lg bg-blue-50 p-3">
        <p className="text-xs font-medium text-blue-800">{t("scan.message.explanation")}</p>
        <p className="mt-1 text-sm text-blue-700">{side.explanation}</p>
      </div>

      {/* Findings with their evidence */}
      {side.findings.length > 0 ? (
        <div>
          <h4 className="mb-2 text-sm font-semibold text-slate-900">
            {t("scan.message.findings")} ({side.findings.length})
          </h4>
          <ul className="space-y-3">
            {side.findings.map((finding) => (
              <li key={finding.rule_id} className="rounded-lg border border-slate-200 p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-slate-900">{finding.title}</span>
                  <SeverityBadge severity={finding.severity} />
                  <Badge tone="neutral">{t(formatCategory(finding.category))}</Badge>
                  <span className="text-xs text-slate-500">
                    {t("scan.message.weight")}: {finding.weight}
                  </span>
                </div>
                {side.evidences
                  .filter((ev) => ev.finding_rule_id === finding.rule_id)
                  .map((ev, index) => (
                    <div
                      key={`${finding.rule_id}-${index}`}
                      className="mt-2 border-l-2 border-slate-200 pl-3"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone="neutral">{t(formatEvidenceClass(ev.evidence_class))}</Badge>
                        {ev.source ? (
                          <span className="text-xs text-slate-500">{ev.source}</span>
                        ) : null}
                      </div>
                      {ev.snippet ? (
                        <p className="mt-1 break-words font-mono text-xs text-slate-700">
                          &ldquo;{ev.snippet}&rdquo;
                        </p>
                      ) : null}
                      {ev.notes ? (
                        <p className="mt-1 text-xs text-slate-500">{ev.notes}</p>
                      ) : null}
                    </div>
                  ))}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">
          {t("scan.message.noFindings")}
        </p>
      )}
    </Card>
  );
}

/** A shared/differing indicator chip. */
function IndicatorChip({ indicator }: { indicator: CompareIndicator }) {
  const { t } = useI18n();
  return (
    <li className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2">
      <span className="text-sm font-medium text-slate-800">{indicator.title}</span>
      <Badge tone="neutral">{t(formatCategory(indicator.category))}</Badge>
      <SeverityBadge severity={indicator.severity} />
      <span className="ml-auto font-mono text-xs text-slate-500">{indicator.rule_id}</span>
    </li>
  );
}

function IndicatorGroup({
  title,
  tone,
  indicators,
  testId,
}: {
  title: string;
  tone: "emerald" | "blue" | "amber";
  indicators: CompareIndicator[];
  testId: string;
}) {
  const toneClasses = {
    emerald: "bg-emerald-50 text-emerald-800 border-emerald-200",
    blue: "bg-blue-50 text-blue-800 border-blue-200",
    amber: "bg-amber-50 text-amber-800 border-amber-200",
  }[tone];
  return (
    <div>
      <h4 className={`mb-2 inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold ${toneClasses}`}>
        {title}
        <span data-testid={`${testId}-count`}>{indicators.length}</span>
      </h4>
      {indicators.length > 0 ? (
        <ul className="space-y-2" data-testid={testId}>
          {indicators.map((indicator) => (
            <IndicatorChip key={indicator.rule_id} indicator={indicator} />
          ))}
        </ul>
      ) : (
        <p className="text-sm text-slate-500">—</p>
      )}
    </div>
  );
}

export default function ScanComparePage() {
  const { t } = useI18n();
  const [mode, setMode] = useState<CompareMode>("message");
  const [textA, setTextA] = useState("");
  const [textB, setTextB] = useState("");
  const [urlA, setUrlA] = useState("");
  const [urlB, setUrlB] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CompareResponse | null>(null);
  const mountedRef = useRef(true);
  const compareControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      compareControllerRef.current?.abort();
    };
  }, []);

  function abortComparison() {
    compareControllerRef.current?.abort();
    compareControllerRef.current = null;
    setIsSubmitting(false);
  }

  function switchMode(next: CompareMode) {
    abortComparison();
    setMode(next);
    // A mode switch starts a fresh comparison context: drop the previous
    // result and any error so stale sides are never shown under new tabs.
    setError(null);
    setResult(null);
  }

  function handleNewComparison() {
    abortComparison();
    setTextA("");
    setTextB("");
    setUrlA("");
    setUrlB("");
    setResult(null);
    setError(null);
  }

  async function runComparison(
    submit: (signal: AbortSignal) => Promise<CompareResponse>,
  ) {
    if (isSubmitting) return;
    compareControllerRef.current?.abort();
    const controller = new AbortController();
    compareControllerRef.current = controller;
    setError(null);
    setIsSubmitting(true);
    try {
      const response = await submit(controller.signal);
      if (controller.signal.aborted || !mountedRef.current) return;
      setResult(response);
    } catch (err) {
      if (controller.signal.aborted || !mountedRef.current) return;
      if (err instanceof Error && err.name === "AbortError") return;
      setResult(null);
      setError(errorMessage(err));
    } finally {
      if (compareControllerRef.current === controller) {
        compareControllerRef.current = null;
        if (mountedRef.current) setIsSubmitting(false);
      }
    }
  }

  function handleSubmitMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting) return;
    if (!textA.trim() || !textB.trim()) {
      setError(t("scan.compare.bothRequired"));
      return;
    }
    if (textA.length > MAX_CHARS_MESSAGE || textB.length > MAX_CHARS_MESSAGE) {
      setError(t("scan.compare.tooLong"));
      return;
    }
    // Snapshot the values at submit time so later edits cannot change the
    // request tied to the displayed result.
    const request = { a: textA.trim(), b: textB.trim() };
    void runComparison((signal) => api.scans.compareMessages(request, signal));
  }

  function handleSubmitUrl(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting) return;
    if (!urlA.trim() || !urlB.trim()) {
      setError(t("scan.compare.bothRequired"));
      return;
    }
    if (urlA.length > MAX_CHARS_URL || urlB.length > MAX_CHARS_URL) {
      setError(t("scan.compare.tooLong"));
      return;
    }
    const request = { a: urlA.trim(), b: urlB.trim() };
    void runComparison((signal) => api.scans.compareUrls(request, signal));
  }

  const messageTabRef = useRef<HTMLButtonElement>(null);
  const urlTabRef = useRef<HTMLButtonElement>(null);
  const tabRefs: Record<CompareMode, RefObject<HTMLButtonElement | null>> = {
    message: messageTabRef,
    url: urlTabRef,
  };
  const tabOrder: CompareMode[] = ["message", "url"];

  function handleTabKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight" && event.key !== "Home" && event.key !== "End") {
      return;
    }
    event.preventDefault();
    const current = tabOrder.indexOf(mode);
    let nextIndex = current;
    if (event.key === "ArrowLeft") nextIndex = (current - 1 + tabOrder.length) % tabOrder.length;
    if (event.key === "ArrowRight") nextIndex = (current + 1) % tabOrder.length;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = tabOrder.length - 1;
    const next = tabOrder[nextIndex] ?? "message";
    switchMode(next);
    tabRefs[next].current?.focus();
  }

  const tabClasses = (active: boolean) =>
    `flex-1 rounded-lg px-4 py-2 text-sm font-medium transition-colors ${
      active
        ? "bg-brand-600 text-white shadow-sm"
        : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
    }`;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          {t("scan.compare.title")}
        </h1>
        <p className="mt-1 text-slate-600">{t("scan.compare.subtitle")}</p>
      </header>

      {error ? (
        <Alert tone="error">
          {error}
        </Alert>
      ) : null}

      {/* Mode tabs */}
      <div role="tablist" aria-label={t("scan.compare.title")} className="flex gap-2">
        <button
          ref={messageTabRef}
          id="compare-tab-message"
          type="button"
          role="tab"
          aria-selected={mode === "message"}
          aria-controls="compare-panel-message"
          tabIndex={mode === "message" ? 0 : -1}
          className={tabClasses(mode === "message")}
          onClick={() => switchMode("message")}
          onKeyDown={handleTabKeyDown}
        >
          {t("scan.compare.messageTab")}
        </button>
        <button
          ref={urlTabRef}
          id="compare-tab-url"
          type="button"
          role="tab"
          aria-selected={mode === "url"}
          aria-controls="compare-panel-url"
          tabIndex={mode === "url" ? 0 : -1}
          className={tabClasses(mode === "url")}
          onClick={() => switchMode("url")}
          onKeyDown={handleTabKeyDown}
        >
          {t("scan.compare.urlTab")}
        </button>
      </div>

      {/* Input form */}
      <Card>
        {mode === "message" ? (
          <form
            id="compare-panel-message"
            role="tabpanel"
            aria-labelledby="compare-tab-message"
            onSubmit={handleSubmitMessage}
            className="space-y-4"
            noValidate
          >
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label htmlFor="compare-text-a" className="mb-1 block text-sm font-medium text-slate-700">
                  {t("scan.compare.textALabel")}
                </label>
                <textarea
                  id="compare-text-a"
                  value={textA}
                  onChange={(event) =>
                    setTextA(event.target.value.slice(0, MAX_CHARS_MESSAGE))
                  }
                  rows={7}
                  disabled={isSubmitting}
                  className="w-full resize-y rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
                  placeholder={t("scan.compare.placeholderA")}
                />
                <p className="mt-1 text-right text-xs text-slate-500">
                  {MAX_CHARS_MESSAGE - textA.length} {t("scan.compare.charsRemaining")}
                </p>
              </div>
              <div>
                <label htmlFor="compare-text-b" className="mb-1 block text-sm font-medium text-slate-700">
                  {t("scan.compare.textBLabel")}
                </label>
                <textarea
                  id="compare-text-b"
                  value={textB}
                  onChange={(event) =>
                    setTextB(event.target.value.slice(0, MAX_CHARS_MESSAGE))
                  }
                  rows={7}
                  disabled={isSubmitting}
                  className="w-full resize-y rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
                  placeholder={t("scan.compare.placeholderB")}
                />
                <p className="mt-1 text-right text-xs text-slate-500">
                  {MAX_CHARS_MESSAGE - textB.length} {t("scan.compare.charsRemaining")}
                </p>
              </div>
            </div>
            <div className="flex justify-end gap-3">
              <Button type="button" variant="secondary" onClick={handleNewComparison} disabled={isSubmitting}>
                {t("scan.compare.clear")}
              </Button>
              <Button type="submit" loading={isSubmitting} disabled={isSubmitting || !textA.trim() || !textB.trim()}>
                {isSubmitting ? t("scan.compare.analyzing") : t("scan.compare.compare")}
              </Button>
            </div>
          </form>
        ) : (
          <form
            id="compare-panel-url"
            role="tabpanel"
            aria-labelledby="compare-tab-url"
            onSubmit={handleSubmitUrl}
            className="space-y-4"
            noValidate
          >
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label htmlFor="compare-url-a" className="mb-1 block text-sm font-medium text-slate-700">
                  {t("scan.compare.urlALabel")}
                </label>
                <input
                  id="compare-url-a"
                  type="text"
                  inputMode="url"
                  value={urlA}
                  onChange={(event) => setUrlA(event.target.value.slice(0, MAX_CHARS_URL))}
                  disabled={isSubmitting}
                  autoComplete="off"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
                  placeholder="https://example.com/page1"
                />
              </div>
              <div>
                <label htmlFor="compare-url-b" className="mb-1 block text-sm font-medium text-slate-700">
                  {t("scan.compare.urlBLabel")}
                </label>
                <input
                  id="compare-url-b"
                  type="text"
                  inputMode="url"
                  value={urlB}
                  onChange={(event) => setUrlB(event.target.value.slice(0, MAX_CHARS_URL))}
                  disabled={isSubmitting}
                  autoComplete="off"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
                  placeholder="https://example.com/page2"
                />
              </div>
            </div>
            <p className="flex items-start gap-2 text-xs text-slate-500">
              <Icon name="shield" size={14} className="mt-0.5 shrink-0" />
              {t("scan.compare.urlNote")}
            </p>
            <div className="flex justify-end gap-3">
              <Button type="button" variant="secondary" onClick={handleNewComparison} disabled={isSubmitting}>
                {t("scan.compare.clear")}
              </Button>
              <Button type="submit" loading={isSubmitting} disabled={isSubmitting || !urlA.trim() || !urlB.trim()}>
                {isSubmitting ? t("scan.compare.analyzing") : t("scan.compare.compare")}
              </Button>
            </div>
          </form>
        )}
      </Card>

      {isSubmitting ? <PipelineStages pipelineKind="comparison" consentGiven={false} isRunning /> : null}

      {/* Results */}
      {result ? (
        <div className="space-y-6" data-testid="compare-result">
          <PipelineStages pipelineKind="comparison" consentGiven={false} />
          <div className="grid gap-5 lg:grid-cols-2">
            <SideCard side={result.a} label={t("scan.compare.sideA")} titleKey="scan.compare.textALabel" />
            <SideCard side={result.b} label={t("scan.compare.sideB")} titleKey="scan.compare.textBLabel" />
          </div>

          <Card>
            <CardHeader title={t("scan.compare.breakdown")} />
            <div className="space-y-5">
              <IndicatorGroup
                title={t("scan.compare.sharedIndicators")}
                tone="emerald"
                indicators={result.comparison.shared_indicators}
                testId="compare-shared"
              />
              <IndicatorGroup
                title={t("scan.compare.onlyInA")}
                tone="blue"
                indicators={result.comparison.only_in_a}
                testId="compare-only-a"
              />
              <IndicatorGroup
                title={t("scan.compare.onlyInB")}
                tone="amber"
                indicators={result.comparison.only_in_b}
                testId="compare-only-b"
              />
              {result.comparison.shared_indicators.length === 0 &&
              result.comparison.only_in_a.length === 0 &&
              result.comparison.only_in_b.length === 0 ? (
                <p className="text-sm text-slate-600">
                  {t("scan.compare.noDifferences")} {t("scan.compare.noDifferencesDesc")}
                </p>
              ) : null}
            </div>
          </Card>

          <div className="flex justify-end">
            <Button variant="secondary" onClick={handleNewComparison}>
              <Icon name="refresh" size={16} className="mr-1.5" />
              {t("scan.compare.newComparison")}
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}