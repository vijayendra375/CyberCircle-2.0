"use client";

import Link from "next/link";

import { buttonClasses } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { useI18n } from "@/lib/i18n";

export default function NotFound() {
  const { t } = useI18n();
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
      <Card className="w-full max-w-md text-center">
        <p className="text-5xl font-bold tracking-tight text-brand-700">404</p>
        <h1 className="mt-3 text-xl font-bold text-slate-900">{t("notFound.title")}</h1>
        <p className="mt-2 text-sm text-slate-600">{t("notFound.body")}</p>
        <Link href="/" className={`${buttonClasses("primary", "sm")} mt-5`}>
          {t("notFound.home")}
        </Link>
      </Card>
    </div>
  );
}
