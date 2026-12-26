"use client";

import { Badge } from "@/components/ui/Badge";
import { formatDateTime, formatPercent } from "@/lib/format";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import type { ThreatItemData } from "@/lib/community-api";
import { safeExternalUrl } from "@/lib/url";

/**
 * One published threat-intelligence report (feature 39 A2).
 *
 * Wording discipline: always "published report" — never "observed attack".
 * Source + publication time are shown when supplied; confidence and
 * limitations are always visible; the advisory link (when present) is a
 * plain external link with rel="noopener noreferrer" and is never
 * auto-opened. All content is rendered as plain text.
 */
const FRESHNESS_KEY: Record<ThreatItemData["freshness"], TranslationKey> = {
  fresh: "threats.freshnessFresh",
  stale: "threats.freshnessStale",
  unknown: "threats.freshnessUnknown",
};

const FRESHNESS_TONE: Record<ThreatItemData["freshness"], "low" | "medium" | "neutral"> = {
  fresh: "low",
  stale: "medium",
  unknown: "neutral",
};

export function ThreatItemCard({ item }: { item: ThreatItemData }) {
  const { t } = useI18n();
  return (
    <article className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="min-w-0 flex-1 break-words font-semibold text-slate-900">
          {item.title}
        </h3>
        <Badge tone="neutral">{item.category.replace(/_/g, " ")}</Badge>
      </div>

      <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
        <div className="flex gap-1">
          <dt className="font-medium">{t("threats.itemPublished")}:</dt>
          <dd>
            {item.published_at ? formatDateTime(item.published_at) : t("threats.freshnessUnknown")}
          </dd>
        </div>
        <div className="flex gap-1">
          <dt className="font-medium">{t("threats.itemFetched")}:</dt>
          <dd>{formatDateTime(item.fetched_at)}</dd>
        </div>
        <div className="flex items-center gap-1">
          <dt className="font-medium">{t("threats.itemFreshness")}:</dt>
          <dd>
            <Badge tone={FRESHNESS_TONE[item.freshness]}>
              {t(FRESHNESS_KEY[item.freshness])}
            </Badge>
          </dd>
        </div>
        <div className="flex gap-1">
          <dt className="font-medium">{t("threats.itemConfidence")}:</dt>
          <dd>{formatPercent(item.confidence)}</dd>
        </div>
      </dl>

      <p className="mt-2 text-sm leading-relaxed text-slate-700">{item.summary}</p>

      {item.limitations ? (
        <p className="mt-2 rounded-lg bg-slate-50 p-2 text-xs text-slate-600">
          <span className="font-semibold">{t("threats.itemLimitations")}: </span>
          {item.limitations}
        </p>
      ) : null}

      {item.educational_note ? (
        <p className="mt-2 text-sm text-slate-700">
          <span className="font-semibold">{t("threats.itemEducational")}: </span>
          {item.educational_note}
        </p>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-500">
        <span>
          Source: <span className="font-medium text-slate-700">{item.source}</span>
        </span>
        {(() => {
          // Only validated absolute http(s) URLs are clickable. Anything
          // else (javascript:, data:, malformed) is shown as inert text.
          const href = safeExternalUrl(item.advisory_url);
          if (href) {
            return (
              <a
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                className="font-semibold text-brand-700 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              >
                {t("threats.itemAdvisory")} ↗
              </a>
            );
          }
          if (item.advisory_url) {
            return (
              <span className="break-all text-slate-500">
                {t("threats.itemAdvisory")}: {item.advisory_url}
              </span>
            );
          }
          return null;
        })()}
      </div>
    </article>
  );
}