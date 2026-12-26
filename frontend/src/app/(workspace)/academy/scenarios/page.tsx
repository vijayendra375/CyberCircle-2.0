"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { PageLoading } from "@/components/ui/Feedback";
import { academyApi, type AcademyScenario } from "@/lib/academy-api";
import { errorMessage } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

/** Scenario index (A7): six fictional challenges, clearly labelled. */
export default function ScenariosPage() {
  const { t } = useI18n();
  const [scenarios, setScenarios] = useState<AcademyScenario[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    academyApi
      .scenarios(controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setScenarios(response.scenarios);
        setError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        setError(errorMessage(error));
      });
    return () => controller.abort();
  }, []);

  if (error) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.scenariosTitle")}</h1>
        <Alert tone="error">{error}</Alert>
      </div>
    );
  }

  if (scenarios === null) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.scenariosTitle")}</h1>
        <PageLoading label={t("academy.loading")} />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-slate-900">{t("academy.scenariosTitle")}</h1>
        <p className="text-sm text-slate-600">{t("academy.scenariosSubtitle")}</p>
      </header>
      <ul className="grid gap-3 sm:grid-cols-2">
        {scenarios.map((scenario) => (
          <li key={scenario.slug}>
            <Link
              href={`/academy/scenarios/${scenario.slug}`}
              className="block h-full rounded-xl border border-slate-200 bg-white p-4 transition-shadow hover:shadow-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
            >
              <div className="flex items-start justify-between gap-2">
                <h2 className="font-semibold text-slate-900">{scenario.title}</h2>
                <Badge tone={scenario.kind === "suspicious" ? "high" : "low"}>
                  {scenario.kind === "suspicious"
                    ? t("academy.scenarioSuspicious")
                    : t("academy.scenarioGenuine")}
                </Badge>
              </div>
              <p className="mt-1 text-sm text-slate-600">{scenario.situation}</p>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}