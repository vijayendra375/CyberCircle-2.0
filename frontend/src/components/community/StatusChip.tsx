"use client";

import { useI18n, type TranslationKey } from "@/lib/i18n";
import type { CommunityReportStatus } from "@/lib/community-api";

/**
 * Report status chip (feature 33/36). Status is communicated by TEXT and
 * icon, never colour alone. A pending report is never presented as
 * verified.
 */
const TONE: Record<CommunityReportStatus, string> = {
  pending: "bg-amber-50 text-amber-800 ring-amber-200",
  approved: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  rejected: "bg-slate-100 text-slate-600 ring-slate-200",
};

const ICON: Record<CommunityReportStatus, string> = {
  pending: "◷", // clock face — pending
  approved: "✓", // check — verified
  rejected: "✕", // cross — not published
};

const LABEL_KEY: Record<CommunityReportStatus, TranslationKey> = {
  pending: "community.statusPending",
  approved: "community.statusApproved",
  rejected: "community.statusRejected",
};

export function StatusChip({ status }: { status: CommunityReportStatus }) {
  const { t } = useI18n();
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONE[status]}`}
    >
      <span aria-hidden="true">{ICON[status]}</span>
      {t(LABEL_KEY[status])}
    </span>
  );
}