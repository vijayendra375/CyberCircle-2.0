"use client";

import Link from "next/link";

import { Icon } from "@/components/layout/icons";
import { Badge } from "@/components/ui/Badge";
import { buttonClasses } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { useI18n, type TranslationKey } from "@/lib/i18n";

/**
 * Clearly labelled placeholder for modules scheduled for later phases.
 * It performs no API requests and renders no forms.
 */
export function ComingSoon({
  titleKey,
  phase,
  backHref = "/",
}: {
  titleKey: TranslationKey;
  phase: number;
  backHref?: string;
}) {
  const { t } = useI18n();
  return (
    <div className="mx-auto max-w-2xl">
      <Card className="text-center">
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-500">
          <Icon name="clock" size={26} />
        </div>
        <div className="mb-3 flex flex-wrap items-center justify-center gap-2">
          <h1 className="text-xl font-bold tracking-tight text-slate-900">{t(titleKey)}</h1>
        </div>
        <div className="mb-4 flex flex-wrap items-center justify-center gap-2">
          <Badge tone="neutral">{t("comingSoon.badge")}</Badge>
          <Badge tone="brand">{t("comingSoon.phase", { phase })}</Badge>
        </div>
        <p className="text-sm font-medium text-slate-800">{t("comingSoon.title")}</p>
        <p className="mx-auto mt-2 max-w-lg text-sm text-slate-600">{t("comingSoon.body")}</p>
        <p className="mx-auto mt-4 max-w-lg rounded-xl bg-slate-50 px-4 py-3 text-xs text-slate-600">
          {t("comingSoon.availableNow")}
        </p>
        <div className="mt-6">
          <Link href={backHref} className={buttonClasses("secondary", "sm")}>
            <Icon name="back" size={15} />
            {t("comingSoon.back")}
          </Link>
        </div>
      </Card>
    </div>
  );
}

/** Shown when a non-moderator opens /moderation (the API enforces roles too). */
export function ModerationDenied() {
  const { t } = useI18n();
  return (
    <div className="mx-auto max-w-2xl">
      <Card className="text-center">
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-50 text-amber-600">
          <Icon name="moderation" size={26} />
        </div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900">
          {t("comingSoon.moderationDeniedTitle")}
        </h1>
        <p className="mx-auto mt-2 max-w-lg text-sm text-slate-600">
          {t("comingSoon.moderationDeniedBody")}
        </p>
        <div className="mt-6">
          <Link href="/" className={buttonClasses("secondary", "sm")}>
            <Icon name="back" size={15} />
            {t("common.backToDashboard")}
          </Link>
        </div>
      </Card>
    </div>
  );
}
