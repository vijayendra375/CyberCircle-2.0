"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Icon } from "@/components/layout/icons";
import { useAuth } from "@/components/providers/AuthProvider";
import { RecommendationList } from "@/components/scan/RecommendationList";
import { ScanLearnPanel } from "@/components/scan/ScanLearnPanel";
import { KindBadge, RiskBadge, SeverityBadge } from "@/components/ui/Badges";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonClasses } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { PageLoading } from "@/components/ui/Feedback";
import { ApiError, api, errorMessage } from "@/lib/api";
import { formatDateTime, formatPercent, formatScore } from "@/lib/format";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import type {
  Evidence,
  ExplainResult,
  ScanDetail,
  ScanGraph,
} from "@/lib/types";

// React Flow measures the DOM — never server-render it (feature 21).
const EvidenceGraph = dynamic(() => import("@/components/scan/EvidenceGraph"), {
  ssr: false,
  loading: () => (
    <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">
      Loading the evidence graph…
    </p>
  ),
});

/**
 * Plain-language description for a confidence factor. Falls back to the
 * formatted factor name if the dictionary has no entry (historical factors
 * from older scans must never render raw keys).
 */
function factorDescription(
  t: (key: TranslationKey) => string,
  factor: string,
): string {
  const key = `confidenceFactor.${factor}` as TranslationKey;
  const description = t(key);
  return description === key ? factor.replace(/_/g, " ") : description;
}

function EvidenceItem({ evidence }: { evidence: Evidence }) {
  const { t } = useI18n();
  return (
    <li className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="info">{t(`evidence.${evidence.evidence_class}`)}</Badge>
        {evidence.source ? (
          <code className="text-[11px] text-slate-600">{evidence.source}</code>
        ) : null}
      </div>
      {evidence.snippet ? (
        <pre className="mt-2 whitespace-pre-wrap break-words font-mono text-xs text-slate-800">
          {evidence.snippet}
        </pre>
      ) : null}
      {evidence.notes ? <p className="mt-1.5 text-xs text-slate-600">{evidence.notes}</p> : null}
    </li>
  );
}

export default function ScanDetailPage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const params = useParams<{ id: string }>();
  const rawId = params?.id;
  const scanId = Array.isArray(rawId) ? rawId[0] : rawId;

  const [result, setResult] = useState<{ scanId: string; scan: ScanDetail } | null>(null);
  const [failure, setFailure] = useState<{
    scanId: string;
    kind: "not_found" | "error";
  } | null>(null);
  const [graph, setGraph] = useState<{ scanId: string; graph: ScanGraph | null; failed: boolean } | null>(null);
  const [explain, setExplain] = useState<{
    scanId: string;
    loading: boolean;
    result: ExplainResult | null;
    error: string | null;
  } | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const mountedRef = useRef(true);
  const explainControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      explainControllerRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    // A new scan id invalidates any in-flight explanation request. The
    // rendered explain state is keyed by scanId (explainState below), so a
    // stale result for the previous scan is never shown; no setState here.
    explainControllerRef.current?.abort();
    explainControllerRef.current = null;
  }, [scanId]);

  useEffect(() => {
    if (!user || !scanId) return;
    const controller = new AbortController();
    api.scans
      .get(scanId, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setResult({ scanId, scan: response });
        setFailure(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        const kind =
          error instanceof ApiError && (error.status === 404 || error.status === 422)
            ? "not_found"
            : "error";
        setFailure({ scanId, kind });
      });
    return () => controller.abort();
  }, [user, scanId, reloadKey]);

  // Evidence graph (feature 21): fetched alongside the detail; a graph
  // failure must never break the rest of the page (honest inline error).
  useEffect(() => {
    if (!user || !scanId) return;
    const controller = new AbortController();
    api.scans
      .graph(scanId, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setGraph({ scanId, graph: response, failed: false });
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        setGraph({ scanId, graph: null, failed: true });
      });
    return () => controller.abort();
  }, [user, scanId, reloadKey]);

  // Derived view state: a result (or failure) only applies to the id in the URL.
  const scan = result && result.scanId === scanId ? result.scan : null;
  const failureKind = failure && failure.scanId === scanId ? failure.kind : null;
  const graphState = graph && graph.scanId === scanId ? graph : null;
  const explainState = explain && explain.scanId === scanId ? explain : null;

  async function handleExplain() {
    if (!scanId) return;
    if (explainControllerRef.current) return;
    const controller = new AbortController();
    explainControllerRef.current = controller;
    setExplain({ scanId, loading: true, result: null, error: null });
    try {
      const response = await api.scans.explain(scanId, controller.signal);
      if (controller.signal.aborted || !mountedRef.current) return;
      setExplain({ scanId, loading: false, result: response, error: null });
    } catch (error) {
      if (controller.signal.aborted || !mountedRef.current) return;
      if (error instanceof Error && error.name === "AbortError") return;
      setExplain({
        scanId,
        loading: false,
        result: null,
        error: errorMessage(error),
      });
    } finally {
      if (explainControllerRef.current === controller) {
        explainControllerRef.current = null;
      }
    }
  }

  if (!scan) {
    if (failureKind === "error") {
      return (
        <Card className="mx-auto max-w-lg text-center">
          <h1 className="text-lg font-semibold text-slate-900">{t("common.errorTitle")}</h1>
          <p className="mt-2 text-sm text-slate-600">{t("scanDetail.loadError")}</p>
          <Button
            variant="primary"
            size="sm"
            className="mt-4"
            onClick={() => {
              setFailure(null);
              setReloadKey((key) => key + 1);
            }}
          >
            {t("common.retry")}
          </Button>
        </Card>
      );
    }
    if (failureKind === "not_found" || !scanId) {
      return (
        <Card className="mx-auto max-w-lg text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-500">
            <Icon name="search" size={22} />
          </div>
          <h1 className="text-lg font-bold text-slate-900">{t("scanDetail.notFoundTitle")}</h1>
          <p className="mt-2 text-sm text-slate-600">{t("scanDetail.notFoundBody")}</p>
          <div className="mt-5">
            <Link href="/activity" className={buttonClasses("secondary", "sm")}>
              <Icon name="back" size={15} />
              {t("scanDetail.back")}
            </Link>
          </div>
        </Card>
      );
    }
    return <PageLoading label={t("scanDetail.loading")} />;
  }

  const assessment = scan.assessment;
  const linkedEvidence = (findingId: number) =>
    scan.evidences.filter((evidence) => evidence.finding_id === findingId);
  const generalEvidence = scan.evidences.filter((evidence) => evidence.finding_id === null);

  return (
    <div className="space-y-6">
      <div>
        <Link
          href="/activity"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-brand-800"
        >
          <Icon name="back" size={15} />
          {t("scanDetail.back")}
        </Link>
        <div className="mt-2 flex flex-wrap items-center gap-2.5">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            {t("scanDetail.title")} <span className="text-slate-500">#{scan.id}</span>
          </h1>
          <KindBadge kind={scan.kind} />
          <Badge tone={scan.status === "completed" ? "neutral" : "critical"}>
            {t(`status.${scan.status}`)}
          </Badge>
        </div>
        <p className="mt-1 text-sm text-slate-600">
          <time dateTime={scan.created_at}>{formatDateTime(scan.created_at)}</time>
        </p>
      </div>

      {assessment ? (
        <Card data-testid="assessment-card">
          <div className="grid gap-6 md:grid-cols-[minmax(0,220px)_minmax(0,1fr)]">
            <div className="rounded-xl bg-slate-50 p-4 text-center">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                {t("scanDetail.score")}
              </p>
              <p className="mt-1 text-4xl font-bold tracking-tight text-slate-900">
                {formatScore(assessment.risk_score)}
                <span className="text-lg font-medium text-slate-500"> / 100</span>
              </p>
              <div className="mt-2 flex justify-center">
                <RiskBadge level={assessment.risk_level} />
              </div>
              <p className="mt-3 text-xs text-slate-500">
                {t("scanDetail.confidence")}: {formatPercent(assessment.confidence)}
              </p>
            </div>
            <div>
              <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                {t("scanDetail.explanation")}
              </h2>
              <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700">
                {assessment.explanation_text}
              </p>
              <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                {assessment.explanation_source === "deterministic" ? (
                  <span className="rounded-full bg-slate-100 px-2.5 py-1">
                    {t("scanDetail.deterministicNote")}
                  </span>
                ) : null}
                <span className="rounded-full bg-slate-100 px-2.5 py-1">
                  {t("scanDetail.aiStatus", { status: t(`ai.${assessment.ai_status}`) })}
                </span>
                <span className="rounded-full bg-slate-100 px-2.5 py-1">
                  {t("scanDetail.scoringVersion", { version: assessment.scoring_version })}
                </span>
              </div>
            </div>
          </div>

          {/* Explainable scoring (feature 22): exact per-rule contributions. */}
          {assessment.score_breakdown && Object.keys(assessment.score_breakdown).length > 0 ? (
            <div className="mt-5 border-t border-slate-100 pt-4">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                {t("scanDetail.breakdownTitle")}
              </h3>
              <table className="mt-2 w-full text-sm" data-testid="score-breakdown">
                <thead>
                  <tr className="text-left text-xs uppercase tracking-wide text-slate-500">
                    <th className="py-1 pr-3 font-medium">{t("scanDetail.breakdownRule")}</th>
                    <th className="py-1 text-right font-medium">
                      {t("scanDetail.breakdownWeight")}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {Object.entries(assessment.score_breakdown).map(([ruleId, weight]) => (
                    <tr key={ruleId}>
                      <td className="py-1.5 pr-3 font-mono text-xs text-slate-600">{ruleId}</td>
                      <td className="py-1.5 text-right font-semibold text-slate-800">
                        {weight > 0 ? `+${weight}` : weight}
                      </td>
                    </tr>
                  ))}
                  <tr>
                    <td className="py-1.5 pr-3 font-medium text-slate-700">
                      {t("scanDetail.breakdownTotal")}
                    </td>
                    <td className="py-1.5 text-right font-bold text-slate-900">
                      {assessment.risk_score} / 100
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          ) : null}

          {/* Confidence assessment (feature 23): factors, separate from risk. */}
          {assessment.confidence_factors &&
          Object.keys(assessment.confidence_factors).length > 0 ? (
            <div className="mt-5 border-t border-slate-100 pt-4">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                {t("scanDetail.confidenceFactorsTitle")}
              </h3>
              <p className="mt-1 text-xs text-slate-500">
                {t("scanDetail.confidenceFactorsNote")}
              </p>
              <dl className="mt-2 space-y-1.5 text-sm" data-testid="confidence-factors">
                {Object.entries(assessment.confidence_factors).map(([factor, value]) => (
                  <div key={factor} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
                    <dt className="w-44 shrink-0 text-xs font-medium capitalize text-slate-600">
                      {factor.replace(/_/g, " ")}
                    </dt>
                    <dd className="text-xs font-semibold text-slate-800">
                      {typeof value === "number" ? formatPercent(value) : String(value)}
                    </dd>
                    <dd className="min-w-0 flex-1 text-xs text-slate-500">
                      {factorDescription(t, factor)}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          ) : null}
        </Card>
      ) : (
        <Card>
          <p className="text-sm text-slate-600">{t("scanDetail.findingsEmpty")}</p>
        </Card>
      )}

      {/* AI explanation (feature 25) — optional, labeled wording; the
          deterministic explanation above is always the record of authority. */}
      {assessment ? (
        <Card data-testid="ai-explanation-card">
          <CardHeader title={t("scanDetail.aiTitle")} />
          {assessment.ai_explanation_text ? (
            <div data-testid="ai-explanation-text">
              <Badge tone="info">{t("scanDetail.aiGeneratedBadge")}</Badge>
              <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700">
                {assessment.ai_explanation_text}
              </p>
              <p className="mt-2 text-xs text-slate-500">
                {t("scanDetail.aiGeneratedNote")}
              </p>
            </div>
          ) : explainState?.loading ? (
            <p className="text-sm text-slate-500" role="status">
              {t("scanDetail.aiLoading")}
            </p>
          ) : explainState?.error ? (
            <div className="space-y-3">
              <p className="text-sm text-red-700">{explainState.error}</p>
              <Button
                variant="secondary"
                size="sm"
                loading={explainState?.loading}
                disabled={Boolean(explainState?.loading)}
                onClick={() => void handleExplain()}
              >
                {t("scanDetail.aiRetry")}
              </Button>
            </div>
          ) : explainState?.result ? (
            explainState.result.ai_explanation ? (
              <div data-testid="ai-explanation-text">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="info">{t("scanDetail.aiGeneratedBadge")}</Badge>
                  <Badge tone="low">{t(`ai.${explainState.result.ai_status}`)}</Badge>
                </div>
                <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700">
                  {explainState.result.ai_explanation}
                </p>
                <p className="mt-2 text-xs text-slate-500">
                  {t("scanDetail.aiGeneratedNote")}
                </p>
              </div>
            ) : (
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="neutral">{t("scanDetail.aiUnavailable")}</Badge>
                  <Badge tone="neutral">
                    {t(`ai.${explainState.result.ai_status}`)}
                  </Badge>
                </div>
                <p className="text-sm text-slate-600">{explainState.result.message}</p>
                <Button
                  variant="secondary"
                  size="sm"
                  loading={explainState.loading}
                  disabled={explainState.loading}
                  onClick={() => void handleExplain()}
                >
                  {t("scanDetail.aiRetry")}
                </Button>
              </div>
            )
          ) : (
            <div className="space-y-2">
              <p className="text-sm text-slate-600">
                {t("scanDetail.aiGeneratedNote")}
              </p>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void handleExplain()}
                data-testid="ai-explain-button"
              >
                {t("scanDetail.aiButton")}
              </Button>
            </div>
          )}
        </Card>
      ) : null}

      {scan.message_scan ? (
        <Card>
          <CardHeader title={t("scanDetail.contentTitle")} />
          <pre className="whitespace-pre-wrap break-words rounded-xl bg-slate-50 p-4 font-mono text-sm leading-relaxed text-slate-800">
            {scan.message_scan.content}
          </pre>
          <p className="mt-2 text-xs text-slate-500">
            {scan.message_scan.char_count} chars · {scan.message_scan.language}
          </p>
        </Card>
      ) : null}

      {scan.url_scan ? (
        <Card>
          <CardHeader title={t("scanDetail.urlTitle")} />
          <p className="text-xs text-slate-500">{t("scanDetail.urlRaw")}</p>
          <code className="mt-1 block whitespace-pre-wrap break-all rounded-xl bg-slate-50 p-4 text-sm text-slate-800">
            {scan.url_scan.url_raw}
          </code>
          <p className="mt-2 text-xs text-slate-500">{t("scanDetail.urlSafetyNote")}</p>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs text-slate-500">{t("scanDetail.domain")}</dt>
              <dd className="break-all font-medium text-slate-900">{scan.url_scan.domain}</dd>
            </div>
            {scan.url_scan.domain_punycode ? (
              <div>
                <dt className="text-xs text-slate-500">{t("scanDetail.punycode")}</dt>
                <dd className="break-all font-mono text-xs text-slate-800">
                  {scan.url_scan.domain_punycode}
                </dd>
              </div>
            ) : null}
          </dl>
          {scan.url_scan.is_punycode ? (
            <div className="mt-3">
              <Badge tone="high">{t("scanDetail.punycodeYes")}</Badge>
            </div>
          ) : null}
        </Card>
      ) : null}

      <Card>
        <CardHeader title={t("scanDetail.findingsTitle", { count: scan.findings.length })} />
        {scan.findings.length === 0 ? (
          <p className="text-sm text-slate-600">{t("scanDetail.findingsEmpty")}</p>
        ) : (
          <ul className="space-y-4">
            {scan.findings.map((finding) => {
              const evidenceForFinding = linkedEvidence(finding.id);
              return (
                <li
                  key={finding.id}
                  className="rounded-xl border border-slate-200 p-4"
                  data-finding-id={finding.id}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <SeverityBadge severity={finding.severity} />
                    <h3 className="text-sm font-semibold text-slate-900">{finding.title}</h3>
                    <span className="ml-auto text-xs font-semibold text-slate-700">
                      {t("scanDetail.findingsWeight", { weight: finding.weight })}
                    </span>
                  </div>
                  <p className="mt-1.5 text-sm text-slate-600">{finding.description}</p>
                  <p className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                    <code>{finding.rule_id}</code>
                    <span aria-hidden="true">·</span>
                    <span>
                      {t("scanDetail.findingCategory")}:{" "}
                      {t(`category.${finding.category}` as TranslationKey)}
                    </span>
                  </p>
                  {evidenceForFinding.length > 0 ? (
                    <div className="mt-3">
                      <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                        {t("scanDetail.findingEvidence")}
                      </p>
                      <ul className="space-y-2">
                        {evidenceForFinding.map((evidence) => (
                          <EvidenceItem key={evidence.id} evidence={evidence} />
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}

        {generalEvidence.length > 0 ? (
          <div className="mt-5">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
              {t("scanDetail.generalEvidence")}
            </p>
            <ul className="space-y-2">
              {generalEvidence.map((evidence) => (
                <EvidenceItem key={evidence.id} evidence={evidence} />
              ))}
            </ul>
          </div>
        ) : null}

        {scan.evidences.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">{t("scanDetail.evidenceNone")}</p>
        ) : null}
      </Card>

      {/* Safety recommendations (feature 26) — derived from the findings above. */}
      {scan.recommendations.length > 0 ? (
        <Card>
          <CardHeader title={t("scanDetail.recommendationsTitle")} />
          <RecommendationList recommendations={scan.recommendations} />
        </Card>
      ) : null}

      {/* Evidence graph (feature 21) — visual summary; the lists above remain
          the accessible equivalent. A graph failure never breaks the page. */}
      <Card>
        <CardHeader title={t("scanDetail.graphTitle")} />
        {graphState === null ? (
          <p className="text-sm text-slate-500">{t("scanDetail.graphLoading")}</p>
        ) : graphState.failed || graphState.graph === null ? (
          <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
            {t("scanDetail.graphError")}
          </p>
        ) : (
          <EvidenceGraph graph={graphState.graph} />
        )}
      </Card>

      {/* Learn from this scan (feature 28) — Academy lessons matched to the
          finding categories; a failure here never breaks the scan page. */}
      <Card>
        <CardHeader title={t("academy.learnFromScan")} />
        <ScanLearnPanel scanId={scan.id} />
      </Card>

      <p className="text-xs text-slate-500">{t("scanDetail.demoNote")}</p>
    </div>
  );
}
