"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";

import { Pagination } from "@/components/community/Pagination";
import { SourceStateBadge } from "@/components/threats/SourceStateBadge";
import { ThreatItemCard } from "@/components/threats/ThreatItemCard";
import { useAuth } from "@/components/providers/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/Feedback";
import {
  communityApi,
  isBackendNotConnected,
  isModerationRole,
  type ThreatItemData,
  type ThreatStatus,
} from "@/lib/community-api";
import { errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

/**
 * Live Cyber Threat Intelligence monitor + Community Threat Radar view
 * (feature 39, Module H).
 *
 * Honesty rules enforced here:
 * - The true source state (live / cached / synthetic demonstration /
 *   unavailable) comes from the backend and is always displayed.
 * - Items are presented as "published reports" — never as observed
 *   attacks; no invented statistics, incidents or geographic claims.
 * - The trend chart counts ONLY items actually retrieved.
 * - No feed configured ⇒ an honest unavailable state; nothing is
 *   simulated.
 */

// Matches the backend's fixed page size for threat items
// (app/services/threat_feeds.py: PAGE_SIZE = 20); the page number is sent
// straight to the server, so the UI must count the same page size.
const PAGE_SIZE = 20;

const ThreatTrendChart = dynamic(
  () => import("@/components/threats/ThreatTrendChart").then((mod) => mod.ThreatTrendChart),
  {
    ssr: false,
    loading: () => (
      <div className="h-56 w-full animate-pulse rounded-lg bg-slate-100" aria-hidden="true" />
    ),
  },
);

interface CategoryCount {
  category: string;
  count: number;
}

export default function ThreatsPage() {
  const { t } = useI18n();
  const { user } = useAuth();

  const [status, setStatus] = useState<ThreatStatus | null>(null);
  const [statusNotConnected, setStatusNotConnected] = useState(false);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [items, setItems] = useState<ThreatItemData[] | null>(null);
  const [total, setTotal] = useState(0);
  const [itemsNotConnected, setItemsNotConnected] = useState(false);
  const [itemsError, setItemsError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [category, setCategory] = useState("");
  const [freshness, setFreshness] = useState("");
  const [search, setSearch] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshFeedback, setRefreshFeedback] = useState<
    { tone: "success" | "error" | "warning"; text: string } | null
  >(null);

  useEffect(() => {
    const controller = new AbortController();
    communityApi
      .threatStatus(controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setStatus(response);
        setStatusNotConnected(false);
        setStatusError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        if (isBackendNotConnected(error)) {
          setStatusNotConnected(true);
          setStatusError(null);
        } else {
          // Never leave the source card stuck on "Loading" forever.
          setStatusError(errorMessage(error));
        }
      });
    return () => controller.abort();
  }, [reloadKey]);

  useEffect(() => {
    const controller = new AbortController();
    // Stale-while-revalidate: initial skeleton comes from the initial
    // state; filter/page changes keep the current list visible meanwhile.
    communityApi
      .threatItems(
        {
          page,
          category: category || undefined,
          freshness: freshness || undefined,
          q: search || undefined,
        },
        controller.signal,
      )
      .then((response) => {
        if (controller.signal.aborted) return;
        setItems(response.items);
        setTotal(response.total);
        setItemsNotConnected(false);
        setItemsError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        if (isBackendNotConnected(error)) {
          setItemsNotConnected(true);
          setItems([]);
          setTotal(0);
          setItemsError(null);
        } else {
          setItems(null);
          setTotal(0);
          setItemsError(errorMessage(error));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [page, category, freshness, search, reloadKey]);

  const categories = useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of items ?? []) {
      counts.set(item.category, (counts.get(item.category) ?? 0) + 1);
    }
    return [...counts.entries()]
      .map(([cat, count]): CategoryCount => ({ category: cat, count }))
      .sort((a, b) => b.count - a.count || a.category.localeCompare(b.category));
  }, [items]);

  const itemCategories = useMemo(() => {
    const seen = new Set<string>();
    for (const item of items ?? []) seen.add(item.category);
    return [...seen].sort();
  }, [items]);

  async function refresh() {
    setRefreshing(true);
    setRefreshFeedback(null);
    try {
      const result = await communityApi.refreshThreats();
      // Honest outcomes only: "ok" is the ONLY successful refresh.
      if (result.status === "ok") {
        setRefreshFeedback({ tone: "success", text: t("threats.refreshSuccess") });
        setReloadKey((key) => key + 1);
      } else if (result.status === "no_provider") {
        setRefreshFeedback({
          tone: "warning",
          text: t("threats.refreshNoProvider"),
        });
      } else if (result.status === "throttled") {
        setRefreshFeedback({
          tone: "warning",
          text: t("threats.refreshThrottled"),
        });
      } else {
        setRefreshFeedback({ tone: "error", text: t("threats.refreshFailed") });
      }
    } catch (error) {
      setRefreshFeedback({
        tone: "error",
        text: isBackendNotConnected(error)
          ? t("threats.notConnected")
          : errorMessage(error),
      });
    } finally {
      setRefreshing(false);
    }
  }

  const notConnected = itemsNotConnected || statusNotConnected;

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-slate-900">{t("threats.title")}</h1>
        <p className="text-sm text-slate-600">{t("threats.subtitle")}</p>
      </header>

      <Alert tone="info">{t("threats.wordingNote")}</Alert>

      {notConnected ? (
        <Alert tone="warning">{t("threats.notConnected")}</Alert>
      ) : null}

      {/* --- Source status ------------------------------------------------ */}
      <section aria-labelledby="threats-source-heading" className="space-y-2">
        <h2 id="threats-source-heading" className="text-lg font-semibold text-slate-900">
          {t("threats.sourceStateTitle")}
        </h2>
        <Card>
          {statusError ? (
            <Alert tone="error">
              {statusError}{" "}
              <button
                type="button"
                onClick={() => {
                  setStatusError(null);
                  setReloadKey((key) => key + 1);
                }}
                className="font-semibold underline"
              >
                {t("common.retry")}
              </button>
            </Alert>
          ) : status === null && notConnected ? (
            <SourceStateBadge state="unavailable" />
          ) : status === null ? (
            <p className="text-sm text-slate-500">{t("common.loading")}</p>
          ) : (
            <div className="space-y-2">
              <SourceStateBadge state={status.mode} />
              <dl className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
                <div className="flex gap-1">
                  <dt className="font-medium">{t("threats.lastRefreshed")}:</dt>
                  <dd>
                    {status.last_refreshed_at
                      ? formatDateTime(status.last_refreshed_at)
                      : t("threats.freshnessUnknown")}
                  </dd>
                </div>
                {status.ttl_minutes != null ? (
                  <div className="flex gap-1">
                    <dt className="font-medium">{t("threats.ttl")}:</dt>
                    <dd>{status.ttl_minutes} min</dd>
                  </div>
                ) : null}
                <div className="flex gap-1">
                  <dt className="font-medium">Items:</dt>
                  <dd>{status.items_count}</dd>
                </div>
              </dl>
              {isModerationRole(user?.role) ? (
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    loading={refreshing}
                    disabled={refreshing || notConnected}
                    onClick={() => void refresh()}
                  >
                    {t("threats.refreshButton")}
                  </Button>
                  <p className="text-xs text-slate-500">{t("threats.refreshNote")}</p>
                </div>
              ) : null}
              <div aria-live="polite">
                {refreshFeedback ? (
                  <Alert tone={refreshFeedback.tone}>
                    {refreshFeedback.text}
                  </Alert>
                ) : null}
              </div>
            </div>
          )}
        </Card>
      </section>

      {/* --- Items --------------------------------------------------------- */}
      <section aria-labelledby="threats-items-heading" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="threats-items-heading" className="text-lg font-semibold text-slate-900">
            {t("threats.itemsTitle")}
          </h2>
          <div className="flex flex-wrap items-end gap-2">
            <div className="flex flex-col gap-1">
              <label htmlFor="threat-category" className="text-xs font-medium text-slate-600">
                {t("threats.filterCategory")}
              </label>
              <select
                id="threat-category"
                value={category}
                onChange={(event) => {
                  setCategory(event.target.value);
                  setPage(1);
                }}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              >
                <option value="">{t("threats.filterAll")}</option>
                {itemCategories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat.replace(/_/g, " ")}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor="threat-freshness" className="text-xs font-medium text-slate-600">
                {t("threats.filterFreshness")}
              </label>
              <select
                id="threat-freshness"
                value={freshness}
                onChange={(event) => {
                  setFreshness(event.target.value);
                  setPage(1);
                }}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              >
                <option value="">{t("threats.filterAll")}</option>
                <option value="fresh">{t("threats.freshnessFresh")}</option>
                <option value="stale">{t("threats.freshnessStale")}</option>
                <option value="unknown">{t("threats.freshnessUnknown")}</option>
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor="threat-search" className="text-xs font-medium text-slate-600">
                {t("threats.searchLabel")}
              </label>
              <input
                id="threat-search"
                type="search"
                value={search}
                placeholder={t("threats.searchPlaceholder")}
                onChange={(event) => {
                  setSearch(event.target.value);
                  setPage(1);
                }}
                className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              />
            </div>
          </div>
        </div>

        {loading ? (
          <div className="space-y-2" aria-busy="true">
            {[0, 1].map((index) => (
              <div
                key={index}
                className="h-32 animate-pulse rounded-xl border border-slate-200 bg-slate-100"
              />
            ))}
          </div>
        ) : itemsError ? (
          <Alert tone="error">
            {itemsError}{" "}
            <button
              type="button"
              onClick={() => {
                setItemsError(null);
                setLoading(true);
                setReloadKey((key) => key + 1);
              }}
              className="font-semibold underline"
            >
              {t("common.retry")}
            </button>
          </Alert>
        ) : items && items.length > 0 ? (
          <>
            <ul className="space-y-3">
              {items.map((item) => (
                <li key={item.id}>
                  <ThreatItemCard item={item} />
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              total={total}
              pageSize={PAGE_SIZE}
              disabled={loading}
              onPrev={() => setPage((current) => Math.max(1, current - 1))}
              onNext={() => setPage((current) => current + 1)}
            />
          </>
        ) : (
          <Card>
            <EmptyState title={t("threats.itemsEmpty")} body={t("threats.stateUnavailableNote")} />
          </Card>
        )}
      </section>

      {/* --- Trend chart: counts from retrieved items only ------------------ */}
      {categories.length > 0 ? (
        <section aria-labelledby="threats-trend-heading" className="space-y-2">
          <h2 id="threats-trend-heading" className="text-lg font-semibold text-slate-900">
            {t("threats.trendTitle")}
          </h2>
          <p className="text-xs text-slate-500">{t("threats.trendNote")}</p>
          <Card>
            <ThreatTrendChart data={categories} label={t("threats.trendTitle")} />
          </Card>
        </section>
      ) : null}
    </div>
  );
}