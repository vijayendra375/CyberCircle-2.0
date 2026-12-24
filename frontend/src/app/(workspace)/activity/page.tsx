"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { Icon } from "@/components/layout/icons";
import { useAuth } from "@/components/providers/AuthProvider";
import { RiskBadge } from "@/components/ui/Badges";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonClasses } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState, PageLoading } from "@/components/ui/Feedback";
import { Alert } from "@/components/ui/Alert";
import { api, errorMessage } from "@/lib/api";
import { formatDateTime, formatPercent, formatScore } from "@/lib/format";
import { useI18n } from "@/lib/i18n";
import type { ActivityItem } from "@/lib/types";

const PAGE_SIZE = 10;

export default function ActivityPage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const [items, setItems] = useState<ActivityItem[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const mountedRef = useRef(true);
  const loadingMoreRef = useRef(false);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    api.activity
      .list({ limit: PAGE_SIZE }, controller.signal)
      .then((page) => {
        if (controller.signal.aborted) return;
        setItems(page.items);
        setNextCursor(page.next_cursor);
        setStatus("ready");
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        setStatus("error");
      });
    return () => controller.abort();
  }, [user, reloadKey]);

  const loadMore = useCallback(async () => {
    if (!nextCursor || loadingMoreRef.current) return;
    loadingMoreRef.current = true;
    setLoadingMore(true);
    setMoreError(null);
    try {
      const page = await api.activity.list({ limit: PAGE_SIZE, cursor: nextCursor });
      if (!mountedRef.current) return;
      setItems((previous) => {
        const seen = new Set(previous.map((item) => item.id));
        return [...previous, ...page.items.filter((item) => !seen.has(item.id))];
      });
      setNextCursor(page.next_cursor);
    } catch (error) {
      if (!mountedRef.current) return;
      setMoreError(errorMessage(error));
    } finally {
      loadingMoreRef.current = false;
      if (mountedRef.current) setLoadingMore(false);
    }
  }, [nextCursor]);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
          {t("activity.title")}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{t("activity.subtitle")}</p>
      </header>

      {status === "loading" ? <PageLoading label={t("activity.loading")} /> : null}

      {status === "error" ? (
        <Card className="mx-auto max-w-lg text-center">
          <h2 className="text-base font-semibold text-slate-900">{t("common.errorTitle")}</h2>
          <p className="mt-2 text-sm text-slate-600">{t("common.errorBody")}</p>
          <Button
            variant="primary"
            size="sm"
            className="mt-4"
            onClick={() => {
              // A full reload supersedes any pending "load more" attempt.
              loadingMoreRef.current = false;
              setLoadingMore(false);
              setMoreError(null);
              setStatus("loading");
              setReloadKey((key) => key + 1);
            }}
          >
            {t("common.retry")}
          </Button>
        </Card>
      ) : null}

      {status === "ready" && items.length === 0 ? (
        <Card>
          <EmptyState
            title={t("activity.emptyTitle")}
            body={t("activity.emptyBody")}
            icon={<Icon name="activity" size={26} />}
            action={
              <Link href="/" className={buttonClasses("secondary", "sm")}>
                {t("common.backToDashboard")}
              </Link>
            }
          />
        </Card>
      ) : null}

      {status === "ready" && items.length > 0 ? (
        <>
          <p className="text-sm text-slate-600" data-testid="activity-count">
            {t("activity.count", { count: items.length })}
          </p>
          <Card padded={false} className="overflow-hidden">
            <ol className="divide-y divide-slate-100" data-testid="activity-list">
              {items.map((item) => (
                <li key={item.id}>
                  <Link
                    href={`/scan/${item.id}`}
                    className="group flex items-start gap-3 px-4 py-4 transition-colors hover:bg-slate-50 sm:px-5"
                    data-activity-id={item.id}
                  >
                    <span
                      className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-500 group-hover:bg-brand-50 group-hover:text-brand-700"
                      aria-hidden="true"
                    >
                      <Icon name={item.kind === "message" ? "message" : "link"} size={17} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone="brand">{t(`kind.${item.kind}`)}</Badge>
                        <RiskBadge level={item.risk_level} />
                        {item.status === "failed" ? (
                          <Badge tone="critical">{t("status.failed")}</Badge>
                        ) : null}
                        <time
                          dateTime={item.created_at}
                          className="text-xs text-slate-500"
                        >
                          {formatDateTime(item.created_at)}
                        </time>
                      </div>
                      <p className="mt-1.5 line-clamp-2 text-sm text-slate-700 group-hover:text-slate-900">
                        {item.excerpt}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {t("scanDetail.score")}: {formatScore(item.risk_score)} ·{" "}
                        {t("scanDetail.confidence")}: {formatPercent(item.confidence)}
                      </p>
                    </div>
                    <span className="mt-1 text-slate-400 group-hover:text-brand-700">
                      <Icon name="back" size={16} className="rotate-180" />
                      <span className="sr-only">{t("activity.open")}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ol>
          </Card>

          <div className="flex flex-col items-center gap-2 pt-1">
            {moreError ? (
              <Alert tone="error" className="w-full max-w-md text-center">
                {`${t("activity.loadError")} ${moreError}`}
              </Alert>
            ) : null}
            {nextCursor ? (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void loadMore()}
                loading={loadingMore}
                disabled={loadingMore}
              >
                {loadingMore ? t("activity.loadingMore") : t("activity.loadMore")}
              </Button>
            ) : (
              <p className="text-xs text-slate-500">{t("activity.end")}</p>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
}
