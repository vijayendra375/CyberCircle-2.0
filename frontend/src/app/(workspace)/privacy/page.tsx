"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { useAuth } from "@/components/providers/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { PageLoading } from "@/components/ui/Feedback";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { ApiError, api, errorMessage } from "@/lib/api";
import { fileStamp } from "@/lib/format";
import { useI18n } from "@/lib/i18n";
import type { PrivacyOverview, PrivacySettings } from "@/lib/types";

function PrivacyControls({
  settings,
  onSaved,
}: {
  settings: PrivacySettings;
  onSaved: (settings: PrivacySettings) => void;
}) {
  const { t } = useI18n();
  const [aiEnabled, setAiEnabled] = useState(settings.ai_explanations_enabled);
  const [communitySharing, setCommunitySharing] = useState(settings.community_sharing);
  const [retentionMonths, setRetentionMonths] = useState(String(settings.retention_months));
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setSaved(false);
    setFormError(null);
    setFieldErrors({});
    const parsedRetention = Number(retentionMonths);
    try {
      const updated = await api.privacy.update({
        ai_explanations_enabled: aiEnabled,
        community_sharing: communitySharing,
        retention_months: Number.isFinite(parsedRetention) ? parsedRetention : 0,
      });
      onSaved(updated);
      setAiEnabled(updated.ai_explanations_enabled);
      setCommunitySharing(updated.community_sharing);
      setRetentionMonths(String(updated.retention_months));
      setSaved(true);
    } catch (error) {
      if (error instanceof ApiError) {
        setFieldErrors(error.fieldErrors());
        setFormError(error.message);
      } else {
        setFormError(errorMessage(error));
      }
    } finally {
      setSaving(false);
    }
  };

  const toggleClass =
    "h-5 w-5 shrink-0 rounded border-slate-300 text-brand-600 focus:ring-brand-500";

  return (
    <Card>
      <CardHeader title={t("privacy.controlsTitle")} />
      {saved ? (
        <Alert tone="success" className="mb-4">
          {t("privacy.saved")}
        </Alert>
      ) : null}
      {formError ? (
        <Alert tone="error" className="mb-4">
          {formError}
        </Alert>
      ) : null}
      <form onSubmit={(event) => void handleSubmit(event)} className="space-y-5" noValidate>
        <label className="flex cursor-pointer items-start justify-between gap-4 rounded-xl border border-slate-200 p-4">
          <span>
            <span className="block text-sm font-medium text-slate-900">{t("privacy.aiLabel")}</span>
            <span id="privacy-ai-hint" className="mt-1 block text-xs text-slate-500">
              {t("privacy.aiHint")}
            </span>
            {fieldErrors.ai_explanations_enabled ? (
              <span id="privacy-ai-error" role="alert" className="mt-1 block text-xs font-medium text-red-700">
                {fieldErrors.ai_explanations_enabled}
              </span>
            ) : null}
          </span>
          <input
            type="checkbox"
            name="ai_explanations_enabled"
            checked={aiEnabled}
            aria-invalid={Boolean(fieldErrors.ai_explanations_enabled)}
            aria-describedby={
              fieldErrors.ai_explanations_enabled ? "privacy-ai-error" : "privacy-ai-hint"
            }
            onChange={(event) => {
              setAiEnabled(event.target.checked);
              setSaved(false);
            }}
            className={toggleClass}
          />
        </label>

        <label className="flex cursor-pointer items-start justify-between gap-4 rounded-xl border border-slate-200 p-4">
          <span>
            <span className="block text-sm font-medium text-slate-900">
              {t("privacy.communityLabel")}
            </span>
            <span id="privacy-community-hint" className="mt-1 block text-xs text-slate-500">
              {t("privacy.communityHint")}
            </span>
            {fieldErrors.community_sharing ? (
              <span id="privacy-community-error" role="alert" className="mt-1 block text-xs font-medium text-red-700">
                {fieldErrors.community_sharing}
              </span>
            ) : null}
          </span>
          <input
            type="checkbox"
            name="community_sharing"
            checked={communitySharing}
            aria-invalid={Boolean(fieldErrors.community_sharing)}
            aria-describedby={
              fieldErrors.community_sharing ? "privacy-community-error" : "privacy-community-hint"
            }
            onChange={(event) => {
              setCommunitySharing(event.target.checked);
              setSaved(false);
            }}
            className={toggleClass}
          />
        </label>

        <div className="max-w-xs">
          <Input
            label={t("privacy.retentionLabel")}
            name="retention_months"
            type="number"
            inputMode="numeric"
            min={1}
            max={24}
            step={1}
            required
            value={retentionMonths}
            onChange={(event) => {
              setRetentionMonths(event.target.value);
              setSaved(false);
            }}
            hint={t("privacy.retentionHint")}
            error={fieldErrors.retention_months ?? null}
          />
        </div>

        <Button type="submit" loading={saving} disabled={saving}>
          {saving ? t("common.saving") : t("privacy.save")}
        </Button>
      </form>
    </Card>
  );
}

export default function PrivacyPage() {
  const { t } = useI18n();
  const { user, clearSession } = useAuth();
  const router = useRouter();

  const [overview, setOverview] = useState<PrivacyOverview | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [reloadKey, setReloadKey] = useState(0);

  const [exporting, setExporting] = useState(false);
  const [exportMessage, setExportMessage] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const mountedRef = useRef(true);
  const exportControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      exportControllerRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    api.privacy
      .get(controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setOverview(response);
        setStatus("ready");
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        setStatus("error");
      });
    return () => controller.abort();
  }, [user, reloadKey]);

  const handleExport = async () => {
    const controller = new AbortController();
    exportControllerRef.current?.abort();
    exportControllerRef.current = controller;
    setExporting(true);
    setExportMessage(null);
    setExportError(null);
    try {
      const blob = await api.privacy.exportData(controller.signal);
      if (controller.signal.aborted || !mountedRef.current) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `cybercircle-export-${fileStamp()}.json`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setExportMessage(t("privacy.exported"));
    } catch (error) {
      if (controller.signal.aborted || (error instanceof Error && error.name === "AbortError")) {
        return;
      }
      if (!mountedRef.current) return;
      setExportError(`${t("privacy.exportError")} ${errorMessage(error)}`);
    } finally {
      if (exportControllerRef.current === controller) {
        exportControllerRef.current = null;
        if (mountedRef.current) setExporting(false);
      }
    }
  };

  const handleDelete = async () => {
    if (deleting) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      const result = await api.privacy.remove();
      if (!mountedRef.current) return;
      if (!result.account_deleted) {
        // The server did not confirm deletion — never pretend success.
        setDeleteError(t("privacy.deleteError"));
        return;
      }
      setDeleteOpen(false);
      clearSession();
      router.replace("/login?deleted=1");
    } catch (error) {
      if (!mountedRef.current) return;
      setDeleteError(`${t("privacy.deleteError")} ${errorMessage(error)}`);
    } finally {
      if (mountedRef.current) setDeleting(false);
    }
  };

  if (status === "loading") return <PageLoading label={t("privacy.loading")} />;

  if (status === "error" || !overview) {
    return (
      <Card className="mx-auto max-w-lg text-center">
        <h1 className="text-lg font-semibold text-slate-900">{t("common.errorTitle")}</h1>
        <p className="mt-2 text-sm text-slate-600">{t("privacy.loadError")}</p>
        <Button
          variant="primary"
          size="sm"
          className="mt-4"
          onClick={() => {
            setStatus("loading");
            setReloadKey((key) => key + 1);
          }}
        >
          {t("common.retry")}
        </Button>
      </Card>
    );
  }

  const stats = [
    {
      label: t("privacy.whatScans"),
      hint: t("privacy.whatScansHint"),
      value: overview.stored_scans,
    },
    {
      label: t("privacy.whatReports"),
      hint: t("privacy.whatReportsHint"),
      value: overview.stored_reports,
    },
    {
      label: t("privacy.whatSessions"),
      hint: t("privacy.whatSessionsHint"),
      value: overview.active_sessions,
    },
  ];

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
          {t("privacy.title")}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{t("privacy.subtitle")}</p>
      </header>

      <section aria-label={t("privacy.whatTitle")}>
        <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500">
          {t("privacy.whatTitle")}
        </h2>
        <div className="grid gap-4 sm:grid-cols-3">
          {stats.map((stat) => (
            <Card key={stat.label}>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                {stat.label}
              </p>
              <p className="mt-2 text-3xl font-bold tracking-tight text-slate-900">{stat.value}</p>
              <p className="mt-1 text-xs text-slate-500">{stat.hint}</p>
            </Card>
          ))}
        </div>
      </section>

      <PrivacyControls
        settings={overview.settings}
        onSaved={(settings) =>
          setOverview((previous) => (previous ? { ...previous, settings } : previous))
        }
      />

      <p className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
        {t("privacy.retentionNote", { note: overview.retention_note })}
      </p>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader title={t("privacy.exportTitle")} />
          <p className="text-sm text-slate-600">{t("privacy.exportBody")}</p>
          <div className="mt-4">
            <Button
              type="button"
              variant="secondary"
              loading={exporting}
              disabled={exporting}
              onClick={() => void handleExport()}
            >
              {exporting ? t("privacy.exporting") : t("privacy.exportButton")}
            </Button>
          </div>
          {exportMessage ? (
            <Alert tone="success" className="mt-4">
              {exportMessage}
            </Alert>
          ) : null}
          {exportError ? (
            <Alert tone="error" className="mt-4">
              {exportError}
            </Alert>
          ) : null}
        </Card>

        <Card>
          <CardHeader title={t("privacy.securityTitle")} />
          <ul className="space-y-3 text-sm">
            <li>
              <p className="font-medium text-slate-900">{t("privacy.securityPasswordTitle")}</p>
              <p className="mt-0.5 text-xs text-slate-600">{t("privacy.securityPasswordBody")}</p>
            </li>
            <li>
              <p className="font-medium text-slate-900">{t("privacy.securitySessionsTitle")}</p>
              <p className="mt-0.5 text-xs text-slate-600">{t("privacy.securitySessionsBody")}</p>
            </li>
            <li>
              <p className="font-medium text-slate-900">{t("privacy.securityHttpsTitle")}</p>
              <p className="mt-0.5 text-xs text-slate-600">{t("privacy.securityHttpsBody")}</p>
            </li>
            <li>
              <p className="font-medium text-slate-900">{t("privacy.securityDemoTitle")}</p>
              <p className="mt-0.5 text-xs text-slate-600">{t("privacy.securityDemoBody")}</p>
            </li>
          </ul>
        </Card>
      </div>

      <Card className="border-red-200 bg-red-50/40">
        <CardHeader title={t("privacy.deleteTitle")} />
        <p className="max-w-3xl text-sm text-slate-700">{t("privacy.deleteBody")}</p>
        <div className="mt-4">
          <Button
            type="button"
            variant="danger"
            onClick={() => {
              setDeleteError(null);
              setDeleteOpen(true);
            }}
          >
            {t("privacy.deleteButton")}
          </Button>
        </div>
      </Card>

      <Modal open={deleteOpen} titleId="delete-account-title" onClose={() => {
        if (!deleting) setDeleteOpen(false);
      }}>
        <h2 id="delete-account-title" className="text-lg font-bold text-slate-900">
          {t("privacy.modalTitle")}
        </h2>
        <p className="mt-2 text-sm text-slate-600">{t("privacy.modalBody")}</p>
        {deleteError ? (
          <Alert tone="error" className="mt-4">
            {deleteError}
          </Alert>
        ) : null}
        <div className="mt-6 flex flex-wrap justify-end gap-2">
          <Button
            type="button"
            variant="secondary"
            disabled={deleting}
            onClick={() => setDeleteOpen(false)}
          >
            {t("privacy.modalCancel")}
          </Button>
          <Button
            type="button"
            variant="danger"
            loading={deleting}
            disabled={deleting}
            onClick={() => void handleDelete()}
          >
            {deleting ? t("privacy.modalWorking") : t("privacy.modalConfirm")}
          </Button>
        </div>
      </Modal>
    </div>
  );
}
