"use client";

import { Button } from "@/components/ui/Button";
import { useI18n } from "@/lib/i18n";

/**
 * Safe pagination control (features 34/37/39). Real page navigation only —
 * no simulated "load more". Buttons carry accessible names; the page
 * position is announced as text.
 */
export function Pagination({
  page,
  total,
  pageSize,
  onPrev,
  onNext,
  disabled,
}: {
  page: number;
  total: number;
  pageSize: number;
  onPrev: () => void;
  onNext: () => void;
  disabled?: boolean;
}) {
  const { t } = useI18n();
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total === 0) return null;
  return (
    <nav
      aria-label="Pagination"
      className="flex flex-wrap items-center justify-between gap-2"
    >
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={disabled || page <= 1}
        onClick={onPrev}
      >
        ← {t("community.previousPage")}
      </Button>
      <span className="text-xs text-slate-600" role="status">
        {t("community.pageInfo", { page: String(page), pages: String(pages) })}
      </span>
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={disabled || page >= pages}
        onClick={onNext}
      >
        {t("community.nextPage")} →
      </Button>
    </nav>
  );
}