"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Icon } from "@/components/layout/icons";
import { useAuth } from "@/components/providers/AuthProvider";
import { RiskBadge, SeverityBadge } from "@/components/ui/Badges";
import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { EmptyState, Spinner } from "@/components/ui/Feedback";
import { Alert } from "@/components/ui/Alert";
import { api, errorMessage } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import type { SearchResponse, SearchResultType } from "@/lib/types";

const FILTERS: Array<{ value: SearchResultType; labelKey: TranslationKey }> = [
  { value: "all", labelKey: "search.filter.all" },
  { value: "lessons", labelKey: "search.filter.lessons" },
  { value: "scans", labelKey: "search.filter.scans" },
  { value: "alerts", labelKey: "search.filter.alerts" },
];

const DEBOUNCE_MS = 250;

interface FetchState {
  key: string;
  status: "ready" | "error";
  data: SearchResponse | null;
  error: string | null;
}

function SearchView() {
  const { t } = useI18n();
  const { user } = useAuth();
  const searchParams = useSearchParams();
  const [query, setQuery] = useState(() => searchParams.get("q") ?? "");
  const [type, setType] = useState<SearchResultType>("all");
  const [fetchState, setFetchState] = useState<FetchState | null>(null);

  const trimmedQuery = query.trim();
  const active = trimmedQuery.length >= 2;
  // Results are tagged with the query/type they belong to, so switching query
  // or filter immediately shows the loading state without setting state in an effect.
  const requestKey = `${type}\u0000${trimmedQuery}`;

  useEffect(() => {
    if (!user || !active) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      api.search
        .query(trimmedQuery, type, controller.signal)
        .then((response) => {
          if (controller.signal.aborted) return;
          setFetchState({ key: requestKey, status: "ready", data: response, error: null });
        })
        .catch((error: unknown) => {
          if (error instanceof Error && error.name === "AbortError") return;
          if (controller.signal.aborted) return;
          setFetchState({
            key: requestKey,
            status: "error",
            data: null,
            error: errorMessage(error),
          });
        });
    }, DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [active, trimmedQuery, type, requestKey, user]);

  const current = fetchState && fetchState.key === requestKey ? fetchState : null;
  const status: "idle" | "loading" | "ready" | "error" = !active
    ? "idle"
    : current === null
      ? "loading"
      : current.status;
  const results = status === "ready" ? (current?.data ?? null) : null;
  const errorText = status === "error" ? (current?.error ?? null) : null;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
          {t("search.title")}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{t("search.subtitle")}</p>
      </header>

      <Card>
        <div className="max-w-2xl">
          <label htmlFor="global-search" className="mb-1.5 block text-sm font-medium text-slate-800">
            {t("search.label")}
          </label>
          <div className="relative">
            <span
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            >
              <Icon name="search" size={17} />
            </span>
            <input
              id="global-search"
              type="search"
              name="q"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={t("search.placeholder")}
              aria-describedby="global-search-hint"
              autoComplete="off"
              maxLength={100}
              className="block w-full rounded-lg border border-slate-300 bg-white py-2.5 pl-9 pr-3 text-sm text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-brand-500 focus:outline-2 focus:outline-offset-1 focus:outline-brand-500"
            />
          </div>
          <p id="global-search-hint" className="mt-1.5 text-xs text-slate-500">
            {t("search.hint")}
          </p>
        </div>

        <div className="mt-4">
          <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
            {t("search.filter.label")}
          </p>
          <div role="group" aria-label={t("search.filter.label")} className="flex flex-wrap gap-2">
            {FILTERS.map((filter) => {
              const selected = type === filter.value;
              return (
                <button
                  key={filter.value}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => setType(filter.value)}
                  className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                    selected
                      ? "border-brand-600 bg-brand-600 text-white"
                      : "border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50"
                  }`}
                >
                  {t(filter.labelKey)}
                </button>
              );
            })}
          </div>
        </div>
      </Card>

      {status === "idle" ? (
        <Card>
          <EmptyState
            title={t("search.idleTitle")}
            body={t("search.idleBody")}
            icon={<Icon name="search" size={26} />}
          />
        </Card>
      ) : null}

      {status === "loading" ? (
        <div className="flex justify-center py-8">
          <Spinner label={t("search.loading")} />
        </div>
      ) : null}

      {status === "error" ? (
        <Alert tone="error">{`${t("search.error")} ${errorText ?? ""}`}</Alert>
      ) : null}

      {status === "ready" && results ? (
        results.total === 0 ? (
          <Card>
            <EmptyState
              title={t("search.noResultsTitle")}
              body={t("search.noResultsBody", { query: trimmedQuery })}
              icon={<Icon name="search" size={26} />}
            />
          </Card>
        ) : (
          <div className="space-y-6">
            <p className="text-sm font-medium text-slate-700" data-testid="search-summary">
              {t("search.results", { count: results.total, query: results.query })}
            </p>

            {results.lessons.length > 0 ? (
              <section aria-labelledby="search-lessons">
                <h2
                  id="search-lessons"
                  className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500"
                >
                  {t("search.section.lessons")}
                </h2>
                <Card padded={false}>
                  <ul className="divide-y divide-slate-100">
                    {results.lessons.map((lesson) => (
                      <li key={lesson.slug} className="px-4 py-3.5 sm:px-5">
                        <div className="flex flex-wrap items-center gap-2">
                          {/* CC-004 follow-up: Academy lesson pages are live,
                              so results link to them instead of carrying a
                              stale "opens later" note. */}
                          <Link
                            href={`/academy/lessons/${lesson.slug}`}
                            className="rounded text-sm font-semibold text-slate-900 hover:text-brand-800 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
                          >
                            {lesson.title}
                          </Link>
                          <Badge tone="brand">{lesson.module}</Badge>
                          <Badge tone="neutral">
                            {t("search.difficulty", { level: lesson.difficulty })}
                          </Badge>
                          {/* English-only product (D-024): lesson results are
                              always English, so no language badge is shown. */}
                        </div>
                        <p className="mt-1 text-xs text-slate-500">
                          <code>{lesson.slug}</code>
                        </p>
                      </li>
                    ))}
                  </ul>
                </Card>
              </section>
            ) : null}

            {results.scans.length > 0 ? (
              <section aria-labelledby="search-scans">
                <h2
                  id="search-scans"
                  className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500"
                >
                  {t("search.section.scans")}
                </h2>
                <Card padded={false}>
                  <ul className="divide-y divide-slate-100">
                    {results.scans.map((scan) => (
                      <li key={scan.id}>
                        <Link
                          href={`/scan/${scan.id}`}
                          className="group flex items-start justify-between gap-3 px-4 py-3.5 hover:bg-slate-50 sm:px-5"
                          data-search-scan={scan.id}
                        >
                          <div className="min-w-0">
                            <div className="mb-1 flex flex-wrap items-center gap-2">
                              <Badge tone="brand">{t(`kind.${scan.kind}`)}</Badge>
                              <time dateTime={scan.created_at} className="text-xs text-slate-500">
                                {formatDateTime(scan.created_at)}
                              </time>
                            </div>
                            <p className="line-clamp-2 text-sm text-slate-700 group-hover:text-brand-800">
                              {scan.excerpt}
                            </p>
                          </div>
                          <RiskBadge level={scan.risk_level} />
                        </Link>
                      </li>
                    ))}
                  </ul>
                </Card>
              </section>
            ) : null}

            {results.alerts.length > 0 ? (
              <section aria-labelledby="search-alerts">
                <h2
                  id="search-alerts"
                  className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500"
                >
                  {t("search.section.alerts")}
                </h2>
                <Card padded={false}>
                  <ul className="divide-y divide-slate-100">
                    {results.alerts.map((alert) => (
                      <li key={alert.id} className="px-4 py-3.5 sm:px-5">
                        <div className="flex flex-wrap items-center gap-2">
                          <SeverityBadge severity={alert.severity} />
                          <p className="text-sm font-semibold text-slate-900">{alert.title}</p>
                        </div>
                        <p className="mt-1 text-sm text-slate-600">{alert.summary}</p>
                        <p className="mt-1 text-xs text-slate-500">
                          {formatDate(alert.published_at)}{" "}
                          {/* The community radar is live; alerts do not have
                              individual public pages, so the link goes to the
                              radar where the full alert list lives. */}
                          <Link
                            href="/community"
                            className="rounded font-semibold text-brand-700 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
                          >
                            {t("search.alertLink")} →
                          </Link>
                        </p>
                      </li>
                    ))}
                  </ul>
                </Card>
              </section>
            ) : null}

          </div>
        )
      ) : null}
    </div>
  );
}

export default function SearchPage() {
  return (
    <Suspense fallback={<div className="h-40" />}>
      <SearchView />
    </Suspense>
  );
}
