"use client";

import { useEffect, useRef, useState, FormEvent, ChangeEvent } from "react";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { RiskBadge, SeverityBadge, KindBadge } from "@/components/ui/Badges";
import { Alert } from "@/components/ui/Alert";
import { RecommendationList } from "@/components/scan/RecommendationList";
import { PipelineStages } from "@/components/scan/PipelineStages";
import { Icon } from "@/components/layout/icons";
import { api, errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import type { MessageScanCreate, ScanCreateResponse, ScanDetail, Finding, Evidence, RiskLevel, FindingCategory } from "@/lib/types";

const MAX_CHARS = 10_000;

export default function ScanMessagePage() {
  const { t } = useI18n();

  const [text, setText] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [aiConsent, setAiConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ScanDetail | null>(null);
  const mountedRef = useRef(true);
  const scanControllerRef = useRef<AbortController | null>(null);

  const charCount = text.length;
  const charsRemaining = MAX_CHARS - charCount;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      scanControllerRef.current?.abort();
    };
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting) return;
    setError(null);

    if (!text.trim()) {
      setError(t("scan.message.emptyError"));
      return;
    }
    if (charCount > MAX_CHARS) {
      setError(t("scan.message.tooLongError"));
      return;
    }

    scanControllerRef.current?.abort();
    const controller = new AbortController();
    scanControllerRef.current = controller;
    setIsSubmitting(true);
    try {
      // English-only product (D-024): the API records language "en" by default.
      const payload: MessageScanCreate = { text: text.trim(), ai_analysis_consent: aiConsent };
      const response: ScanCreateResponse = await api.scans.createMessage(payload);
      if (controller.signal.aborted || !mountedRef.current) return;
      // Fetch full detail for display
      const detail = await api.scans.get(response.scan_id, controller.signal);
      if (controller.signal.aborted || !mountedRef.current) return;
      setResult(detail);
    } catch (err) {
      if (controller.signal.aborted || !mountedRef.current) return;
      if (err instanceof Error && err.name === "AbortError") return;
      setError(errorMessage(err));
    } finally {
      if (scanControllerRef.current === controller) {
        scanControllerRef.current = null;
        if (mountedRef.current) setIsSubmitting(false);
      }
    }
  }

  function handleTextChange(event: ChangeEvent<HTMLTextAreaElement>) {
    const value = event.target.value;
    if (value.length <= MAX_CHARS) {
      setText(value);
    }
  }

  function handleNewScan() {
    scanControllerRef.current?.abort();
    scanControllerRef.current = null;
    setText("");
    setAiConsent(false);
    setResult(null);
    setError(null);
    setIsSubmitting(false);
  }

  function formatRiskLevel(level: RiskLevel): TranslationKey {
    return `risk.${level}` as TranslationKey;
  }

  function formatCategory(category: FindingCategory): TranslationKey {
    return `category.${category}` as TranslationKey;
  }

  function formatEvidenceClass(cls: Evidence["evidence_class"]): TranslationKey {
    // Reuses the shared evidence-class labels already in the dictionary.
    return `evidence.${cls}` as TranslationKey;
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            {t("scan.message.title")}
          </h1>
          <p className="mt-1 text-slate-600">{t("scan.message.subtitle")}</p>
        </div>
      </header>

      {error && <Alert tone="error">{error}</Alert>}

      {isSubmitting ? <PipelineStages consentGiven={aiConsent} isRunning /> : null}

      {!result ? (
        <Card>
          <form onSubmit={handleSubmit} className="space-y-5">
            <div className="space-y-2">
              <label htmlFor="message-text" className="block text-sm font-medium text-slate-700">
                {t("scan.message.textLabel")}
              </label>
              <textarea
                id="message-text"
                value={text}
                onChange={handleTextChange}
                rows={10}
                className="w-full rounded-lg border border-slate-300 bg-white px-4 py-3 text-base text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20 resize-y"
                placeholder={t("scan.message.placeholder")}
                disabled={isSubmitting}
              />
              <p className={`text-right ${charsRemaining < 100 ? "text-amber-600" : "text-slate-500"}`}>
                {charsRemaining} {t("scan.message.charsRemaining")}
              </p>
            </div>

            <label className="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
              <input
                type="checkbox"
                aria-label="Send message text to Groq for optional review"
                checked={aiConsent}
                onChange={(event) => setAiConsent(event.target.checked)}
                disabled={isSubmitting}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
              />
              <span>
                <span className="block font-medium text-slate-900">Allow optional AI second opinion</span>
                The message text will be sent to Groq, an external AI provider, for an additional review. Leave this unchecked to keep analysis deterministic-only.
              </span>
            </label>
            <div className="flex items-center justify-end gap-3 pt-2">
              <Button
                type="button"
                variant="secondary"
                onClick={handleNewScan}
                disabled={isSubmitting || (!text.trim() && !result)}
              >
                {t("scan.message.clear")}
              </Button>
              <Button type="submit" disabled={isSubmitting || !text.trim() || charCount > MAX_CHARS}>
                {isSubmitting ? t("scan.message.analyzing") : t("scan.message.analyze")}
              </Button>
            </div>
          </form>
        </Card>
      ) : (
        <div className="space-y-6" data-scan-id={result.id}>
          {/* Result header */}
          <Card className="border-l-4 border-l-brand-500">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <KindBadge kind={result.kind} />
                  <RiskBadge level={result.assessment?.risk_level ?? null} />
                </div>
                <p className="mt-1 text-sm text-slate-600">
                  {t("scan.message.analyzedAt")} {formatDateTime(result.created_at)}
                </p>
              </div>
              <div className="flex items-center gap-3">
                <div className="text-right">
                  <p className="text-2xl font-bold text-slate-900" data-testid="scan-score">
                    {result.assessment?.risk_score ?? 0}
                  </p>
                  <p className="text-xs text-slate-500">{t("scan.message.outOf100")}</p>
                </div>
                <Button variant="secondary" onClick={handleNewScan}>
                  <Icon name="refresh" size={16} className="mr-1.5" />
                  {t("scan.message.newScan")}
                </Button>
              </div>
            </div>
          </Card>

          <PipelineStages aiStatus={result.assessment?.ai_status} aiExplanation={result.assessment?.ai_explanation_text} consentGiven={aiConsent} />

          {/* Message scan payload */}
          {result.message_scan && (
            <Card>
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <h3 className="text-lg font-semibold text-slate-900">{t("scan.message.analyzedText")}</h3>
                  <p className="mt-1 text-sm text-slate-500">
                    {result.message_scan.char_count} {t("scan.message.characters")}
                  </p>
                </div>
              </div>
              <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
                <pre className="whitespace-pre-wrap break-words text-sm text-slate-800 font-mono">
                  {result.message_scan.content}
                </pre>
              </div>
            </Card>
          )}

          {/* Assessment */}
          {result.assessment && (
            <Card>
              <h3 className="mb-4 text-lg font-semibold text-slate-900">{t("scan.message.assessment")}</h3>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="rounded-lg bg-slate-50 p-4">
                  <p className="text-sm font-medium text-slate-500">{t("scan.message.riskScore")}</p>
                  <p className="mt-1 text-3xl font-bold text-slate-900">{result.assessment.risk_score}</p>
                </div>
                <div className="rounded-lg bg-slate-50 p-4">
                  <p className="text-sm font-medium text-slate-500">{t("scan.message.confidence")}</p>
                  <p className="mt-1 text-3xl font-bold text-slate-900">
                    {Math.round((result.assessment.confidence ?? 0) * 100)}%
                  </p>
                </div>
                <div className="rounded-lg bg-slate-50 p-4">
                  <p className="text-sm font-medium text-slate-500">{t("scan.message.riskLevel")}</p>
                  <p className="mt-1 text-3xl font-bold text-slate-900 capitalize">
                    {t(formatRiskLevel(result.assessment.risk_level))}
                  </p>
                </div>
              </div>

              <div className="mt-4 rounded-lg bg-blue-50 p-4">
                <p className="text-sm font-medium text-blue-800">{t("scan.message.explanation")}</p>
                <p className="mt-1 text-sm text-blue-700">{result.assessment.explanation_text}</p>
              </div>

              {/* Score breakdown */}
              {result.assessment.score_breakdown && Object.keys(result.assessment.score_breakdown).length > 0 && (
                <details className="mt-4 group">
                  <summary className="flex items-center justify-between cursor-pointer list-none text-sm font-medium text-slate-700">
                    {t("scan.message.scoreBreakdown")}
                    <Icon name="chevron-down" size={16} className="transition-transform group-open:rotate-180" />
                  </summary>
                  <div className="mt-3 space-y-2">
                    {Object.entries(result.assessment.score_breakdown).map(([ruleId, weight]) => (
                      <div key={ruleId} className="flex items-center justify-between text-sm">
                        <span className="text-slate-600">{ruleId}</span>
                        <span className="font-medium text-slate-900">+{weight}</span>
                      </div>
                    ))}
                  </div>
                </details>
              )}

              {/* Confidence factors */}
              {result.assessment.confidence_factors && (
                <details className="mt-4 group">
                  <summary className="flex items-center justify-between cursor-pointer list-none text-sm font-medium text-slate-700">
                    {t("scan.message.confidenceFactors")}
                    <Icon name="chevron-down" size={16} className="transition-transform group-open:rotate-180" />
                  </summary>
                  <div className="mt-3 space-y-2">
                    {Object.entries(result.assessment.confidence_factors).map(([factor, value]) => (
                      <div key={factor} className="flex items-center justify-between text-sm">
                        <span className="text-slate-600 capitalize">{factor.replace(/_/g, " ")}</span>
                        <span className="font-medium text-slate-900">{Math.round((value as number) * 100)}%</span>
                      </div>
                    ))}
                  </div>
                </details>
              )}
            </Card>
          )}

          {/* Findings */}
          {result.findings.length > 0 && (
            <Card>
              <h3 className="mb-4 text-lg font-semibold text-slate-900">
                {t("scan.message.findings")} ({result.findings.length})
              </h3>
              <div className="space-y-3">
                {result.findings.map((finding: Finding) => (
                  <div
                    key={finding.id}
                    className="rounded-lg border border-slate-200 bg-white p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="flex-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <h4 className="font-semibold text-slate-900">{finding.title}</h4>
                          <SeverityBadge severity={finding.severity} />
                          <Badge tone="neutral">{t(formatCategory(finding.category))}</Badge>
                        </div>
                        <p className="mt-1 text-sm text-slate-600">{finding.description}</p>
                        <p className="mt-1 text-xs text-slate-500">
                          {t("scan.message.ruleId")}: {finding.rule_id} • {t("scan.message.weight")}: {finding.weight}
                        </p>
                      </div>
                    </div>

                    {/* Evidence for this finding */}
                    {result.evidences
                      .filter((e) => e.finding_id === finding.id)
                      .map((evidence: Evidence) => (
                        <div
                          key={evidence.id}
                          className="mt-3 ml-6 rounded-lg bg-slate-50 p-3 border-l-2 border-slate-300"
                        >
                          <div className="flex items-center gap-2 text-xs">
                            <Badge tone="neutral">{t(formatEvidenceClass(evidence.evidence_class))}</Badge>
                            {evidence.source && (
                              <span className="text-slate-500">{evidence.source}</span>
                            )}
                          </div>
                          {evidence.snippet && (
                            <p className="mt-1 text-sm text-slate-700 font-mono">
                              &quot;{evidence.snippet}&quot;
                            </p>
                          )}
                          {evidence.notes && (
                            <p className="mt-1 text-xs text-slate-500">{evidence.notes}</p>
                          )}
                        </div>
                      ))}
                  </div>
                ))}
              </div>
            </Card>
          )}

          {/* No findings */}
          {result.findings.length === 0 && result.assessment && (
            <Card className="text-center py-8">
              <Icon name="check-circle" size={48} className="mx-auto mb-3 text-emerald-500" />
              <h3 className="text-lg font-semibold text-slate-900">{t("scan.message.noFindings")}</h3>
              <p className="mt-1 text-slate-600">{t("scan.message.noFindingsDesc")}</p>
            </Card>
          )}

          {/* Safety recommendations (feature 26) */}
          {result.recommendations.length > 0 && (
            <Card>
              <h3 className="mb-4 text-lg font-semibold text-slate-900">
                {t("scanDetail.recommendationsTitle")}
              </h3>
              <RecommendationList recommendations={result.recommendations} />
            </Card>
          )}

          {/* Actions */}
          <div className="flex justify-end">
            <Button variant="secondary" onClick={handleNewScan}>
              <Icon name="refresh" size={16} className="mr-1.5" />
              {t("scan.message.newScan")}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}