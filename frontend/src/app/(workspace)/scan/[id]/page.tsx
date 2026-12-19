"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Icon } from "@/components/layout/icons";
import { useAuth } from "@/components/providers/AuthProvider";
import { KindBadge, RiskBadge, SeverityBadge } from "@/components/ui/Badges";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonClasses } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { PageLoading } from "@/components/ui/Feedback";
import { ApiError, api } from "@/lib/api";
import { formatDateTime, formatPercent, formatScore } from "@/lib/format";
import { useI18n } from "@/lib/i18n";
import type { Evidence, ScanDetail } from "@/lib/types";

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
  const [reloadKey, setReloadKey] = useState(0);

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

  // Derived view state: a result (or failure) only applies to the id in the URL.
  const scan = result && result.scanId === scanId ? result.scan : null;
  const failureKind = failure && failure.scanId === scanId ? failure.kind : null;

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
            {t("scanDetail.title")} <span className="text-slate-400">#{scan.id}</span>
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
                <span className="text-lg font-medium text-slate-400"> / 100</span>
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
        </Card>
      ) : (
        <Card>
          <p className="text-sm text-slate-600">{t("scanDetail.findingsEmpty")}</p>
        </Card>
      )}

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
                      {t("scanDetail.findingCategory")}: {finding.category}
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

      <p className="text-xs text-slate-500">{t("scanDetail.demoNote")}</p>
    </div>
  );
}
