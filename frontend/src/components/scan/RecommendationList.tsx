import { Badge } from "@/components/ui/Badge";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import type { Recommendation } from "@/lib/types";

/**
 * Deterministic safety recommendations (feature 26). Rendered on the scan
 * detail page and both scanner result views so every scan result ends with
 * concrete, evidence-derived advice.
 */
export function RecommendationList({
  recommendations,
}: {
  recommendations: Recommendation[];
}) {
  const { t } = useI18n();
  if (recommendations.length === 0) return null;
  return (
    <ul className="space-y-3" data-testid="recommendation-list">
      {recommendations.map((recommendation, index) => (
        <li
          key={`${recommendation.category ?? "general"}-${index}`}
          className="rounded-lg border border-emerald-200 bg-emerald-50/60 p-3"
        >
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="low">
              {recommendation.category
                ? t(`category.${recommendation.category}` as TranslationKey)
                : t("scanDetail.recommendationsTitle")}
            </Badge>
          </div>
          <p className="mt-1.5 text-sm leading-relaxed text-slate-700">
            {recommendation.text}
          </p>
        </li>
      ))}
    </ul>
  );
}