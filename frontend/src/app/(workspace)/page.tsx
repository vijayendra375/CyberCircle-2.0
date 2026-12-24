"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/providers/AuthProvider";
import { RiskMixChart, WeeklyActivityChart } from "@/components/dashboard/Charts";
import { RiskBadge, SeverityBadge } from "@/components/ui/Badges";
import { buttonClasses } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { EmptyState, PageLoading } from "@/components/ui/Feedback";
import { Icon } from "@/components/layout/icons";
import { api } from "@/lib/api";
import { formatAverageScore, formatDate, formatDateTime, formatScore } from "@/lib/format";
import { useI18n } from "@/lib/i18n";
import type { DashboardSummary } from "@/lib/types";

export default function DashboardPage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    api.dashboard
      .summary(controller.signal)
      .then((summary) => {
        if (controller.signal.aborted) return;
        setData(summary);
        setStatus("ready");
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        setStatus("error");
      });
    return () => controller.abort();
  }, [user, reloadKey]);

  if (status === "loading") {
    return <PageLoading label={t("dash.loading")} />;
  }

  if (status === "error" || !data || !user) {
    return (
      <Card className="mx-auto max-w-lg text-center">
        <h1 className="text-lg font-semibold text-slate-900">{t("common.errorTitle")}</h1>
        <p className="mt-2 text-sm text-slate-600">{t("dash.error")}</p>
        <button
          type="button"
          onClick={() => {
            setStatus("loading");
            setReloadKey((key) => key + 1);
          }}
          className={`${buttonClasses("primary", "sm")} mt-5`}
        >
          {t("common.retry")}
        </button>
      </Card>
    );
  }

  const avgScore = formatAverageScore(data.avg_risk_score);
  const riskTotal =
    data.risk_distribution.low +
    data.risk_distribution.medium +
    data.risk_distribution.high +
    data.risk_distribution.critical;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-brand-700">
            {t("dash.greeting", { name: user.display_name })}
          </p>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            {t("dash.title")}
          </h1>
          <p className="mt-1 text-sm text-slate-600">{t("dash.subtitle")}</p>
        </div>
      </header>

      <section aria-label={t("dash.title")} className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Card>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            {t("dash.stat.scans7d")}
          </p>
          <p
            className="mt-2 text-3xl font-bold tracking-tight text-slate-900"
            data-stat="scans-7d"
          >
            {data.scans_7d}
          </p>
        </Card>
        <Card>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            {t("dash.stat.scans30d")}
          </p>
          <p
            className="mt-2 text-3xl font-bold tracking-tight text-slate-900"
            data-stat="scans-30d"
          >
            {data.scans_30d}
          </p>
        </Card>
        <Card>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            {t("dash.stat.avgRisk")}
          </p>
          <p className="mt-2 text-3xl font-bold tracking-tight text-slate-900" data-stat="avg-risk">
            {avgScore}
          </p>
          {data.avg_risk_score === null ? (
            <p className="mt-1 text-xs text-slate-500">{t("dash.stat.noScore")}</p>
          ) : (
            <p className="mt-1 text-xs text-slate-500">/ 100</p>
          )}
        </Card>
        <Card>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            {t("dash.stat.learning")}
          </p>
          <p className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
            {data.learning.percent}%
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {data.learning.completed} / {data.learning.total}
          </p>
        </Card>
      </section>

      {data.scans_30d === 0 ? (
        <Card className="border-brand-200 bg-brand-50/60">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">{t("dash.empty.title")}</h2>
              <p className="mt-1 max-w-xl text-sm text-slate-600">{t("dash.empty.body")}</p>
            </div>
          </div>
        </Card>
      ) : null}

      <section className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader
            title={t("dash.chart.weeklyTitle")}
            subtitle={t("dash.chart.weeklySubtitle")}
          />
          <WeeklyActivityChart data={data.weekly_activity} />
        </Card>
        <Card>
          <CardHeader title={t("dash.chart.riskTitle")} subtitle={t("dash.chart.riskSubtitle")} />
          <RiskMixChart distribution={data.risk_distribution} />
          {riskTotal > 0 && riskTotal <= 3 ? (
            <p className="mt-3 text-xs text-slate-500">{t("dash.chart.sparse")}</p>
          ) : null}
        </Card>
      </section>

      <div className="grid gap-5 lg:grid-cols-3">
        {/* min-w-0 lets the grid items shrink below their min-content on
            narrow screens; without it a long excerpt token forced the track
            wider than the viewport (horizontal overflow at 320px). */}
        <Card className="min-w-0 lg:col-span-2">
          <CardHeader title={t("dash.recent.title")} />
          {data.recent_scans.length === 0 ? (
            <EmptyState
              title={t("dash.recent.emptyTitle")}
              body={t("dash.recent.emptyBody")}
              icon={<Icon name="message" size={26} />}
              action={
                <>
                  <Link href="/scan/message" className={buttonClasses("primary", "sm")}>
                    {t("dash.recent.tryScan")}
                  </Link>
                  <Link href="/academy" className={buttonClasses("secondary", "sm")}>
                    {t("dash.recent.startLearning")}
                  </Link>
                </>
              }
            />
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.recent_scans.map((scan) => (
                <li key={scan.id}>
                  <Link
                    href={`/scan/${scan.id}`}
                    className="group flex items-start justify-between gap-4 rounded-lg px-2 py-3 transition-colors hover:bg-slate-50"
                    data-scan-id={scan.id}
                  >
                    <div className="min-w-0">
                      <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                        <span className="font-medium text-slate-600">
                          {t(`kind.${scan.kind}`)}
                        </span>
                        <span aria-hidden="true">·</span>
                        <time dateTime={scan.created_at}>{formatDateTime(scan.created_at)}</time>
                      </div>
                      <p className="line-clamp-2 break-words text-sm text-slate-700 group-hover:text-brand-800">
                        {scan.excerpt}
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-col items-end gap-1">
                      <RiskBadge level={scan.risk_level} />
                      <span className="text-xs font-semibold text-slate-700">
                        {t("scanDetail.score")}: {formatScore(scan.risk_score)}
                      </span>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="min-w-0 space-y-5">
          <Card>
            <CardHeader title={t("dash.alerts.title")} />
            {data.active_alerts.length === 0 ? (
              <p className="text-sm text-slate-500">{t("dash.alerts.empty")}</p>
            ) : (
              <ul className="space-y-3">
                {data.active_alerts.map((alert) => (
                  <li
                    key={alert.id}
                    className="rounded-xl border border-slate-200 bg-slate-50/70 p-3"
                    data-alert-id={alert.id}
                  >
                    <div className="mb-1.5 flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={alert.severity} />
                      <span className="text-[11px] font-medium uppercase tracking-wide text-slate-500">
                        {t("dash.alerts.verified")}
                      </span>
                    </div>
                    <p className="text-sm font-medium text-slate-800">{alert.title}</p>
                    <p className="mt-1 text-xs text-slate-500">
                      {alert.category} · {formatDate(alert.published_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card>
            <CardHeader title={t("dash.learning.title")} />
            {data.learning.total === 0 ? (
              <p className="text-sm text-slate-500">{t("dash.learning.empty")}</p>
            ) : (
              <>
                <div className="flex items-baseline justify-between gap-2">
                  <p className="text-sm font-medium text-slate-800">
                    {t("dash.learning.progress", {
                      completed: data.learning.completed,
                      total: data.learning.total,
                    })}
                  </p>
                  <span className="text-sm font-semibold text-brand-700">
                    {data.learning.percent}%
                  </span>
                </div>
                <div
                  className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-100"
                  role="progressbar"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={data.learning.percent}
                  aria-label={t("dash.stat.learning")}
                >
                  <div
                    className="h-full rounded-full bg-brand-600"
                    style={{ width: `${Math.min(100, Math.max(0, data.learning.percent))}%` }}
                  />
                </div>
                <div className="mt-3">
                  <Link href="/academy" className={buttonClasses("secondary", "sm")}>
                    {t("dash.learning.cta")}
                  </Link>
                </div>
              </>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
