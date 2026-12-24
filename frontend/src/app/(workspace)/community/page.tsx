"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { Pagination } from "@/components/community/Pagination";
import { StatusChip } from "@/components/community/StatusChip";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/Feedback";
import {
  categoryLabel,
  communityApi,
  isBackendNotConnected,
  isDuplicateReportError,
  REPORT_CATEGORIES,
  type AlertPage,
  type CommunityAlertItem,
  type MyCommunityReport,
} from "@/lib/community-api";
import { ApiError, errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { Modal } from "@/components/ui/Modal";
import { useI18n } from "@/lib/i18n";

/** Server alias rule (mirrors backend ReportSubmission.alias). */
const ALIAS_PATTERN = /^[A-Za-z0-9 _-]{3,60}$/;

/**
 * Community Threat Radar (features 33, 35, 37).
 *
 * Honesty rules enforced here:
 * - Only PUBLIC approved alerts are listed; pending items never appear.
 * - Every alert is labelled "Verified by moderator" + date; stale alerts
 *   are labelled, not shown as current.
 * - The submission form validates locally and reports real API results —
 *   success, duplicate, or an honest error. Nothing is simulated.
 * - When the Phase 5 backend is not connected, a clear banner says so;
 *   no fake data is ever shown.
 */

// Matches the backend's fixed page size for community alerts
// (app/services/community.py: PAGE_SIZE = 20); the page number is sent
// straight to the server, so the UI must count the same page size.
const PAGE_SIZE = 20;

const SEVERITY_TONE: Record<string, "low" | "medium" | "high" | "critical"> = {
  low: "low",
  medium: "medium",
  high: "high",
  critical: "critical",
};

function AlertCard({ alert }: { alert: CommunityAlertItem }) {
  const { t } = useI18n();
  return (
    <li className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="min-w-0 flex-1 break-words font-semibold text-slate-900">
          {alert.title}
        </h3>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone={SEVERITY_TONE[alert.severity] ?? "neutral"}>
            {t("community.alertSeverity")}: {alert.severity}
          </Badge>
          <Badge tone="neutral">{alert.category.replace(/_/g, " ")}</Badge>
        </div>
      </div>
      <p className="mt-2 text-sm leading-relaxed text-slate-700">{alert.summary}</p>
      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
        <span className="inline-flex items-center gap-1">
          <span aria-hidden="true">✓</span>
          {t("community.alertVerifiedBy")} · {formatDateTime(alert.published_at)}
        </span>
        <span>{t("community.alertCluster", { count: String(alert.cluster_size) })}</span>
        {alert.stale ? (
          <Badge tone="medium">{t("community.alertStale")}</Badge>
        ) : null}
      </div>
    </li>
  );
}

interface FormErrors {
  category?: string;
  description?: string;
  alias?: string;
}

export default function CommunityPage() {
  const { t } = useI18n();

  // --- Verified alerts feed ------------------------------------------- //
  const [alerts, setAlerts] = useState<AlertPage | null>(null);
  const [alertsNotConnected, setAlertsNotConnected] = useState(false);
  const [alertsError, setAlertsError] = useState<string | null>(null);
  const [alertsLoading, setAlertsLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const [alertsReloadKey, setAlertsReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    // Stale-while-revalidate: the initial skeleton shows via the initial
    // state; filter/page changes keep the current list visible until the
    // fresh response lands (no synchronous setState in the effect body).
    communityApi
      .alerts({ page, category: category || undefined, q: search || undefined }, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setAlerts(response);
        setAlertsNotConnected(false);
        setAlertsError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        if (isBackendNotConnected(error)) {
          setAlertsNotConnected(true);
          setAlertsError(null);
        } else {
          setAlertsError(errorMessage(error));
        }
        setAlerts(null);
      })
      .finally(() => {
        if (!controller.signal.aborted) setAlertsLoading(false);
      });
    return () => controller.abort();
  }, [page, category, search, alertsReloadKey]);

  // --- My reports ------------------------------------------------------ //
  const [myReports, setMyReports] = useState<MyCommunityReport[] | null>(null);
  const [myReportsError, setMyReportsError] = useState<string | null>(null);
  const mountedRef = useRef(true);
  const myReportsControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      myReportsControllerRef.current?.abort();
    };
  }, []);

  const loadMyReports = useCallback(() => {
    myReportsControllerRef.current?.abort();
    const controller = new AbortController();
    myReportsControllerRef.current = controller;
    communityApi
      .myReports(controller.signal)
      .then((response) => {
        if (controller.signal.aborted || !mountedRef.current) return;
        setMyReports(response.reports);
        setMyReportsError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted || !mountedRef.current) return;
        // Not-connected is handled by the banner; keep the list empty.
        if (isBackendNotConnected(error)) {
          setMyReports([]);
          setMyReportsError(null);
        } else {
          setMyReportsError(errorMessage(error));
        }
      })
      .finally(() => {
        if (myReportsControllerRef.current === controller) {
          myReportsControllerRef.current = null;
        }
      });
  }, []);

  useEffect(() => {
    loadMyReports();
    return () => {
      myReportsControllerRef.current?.abort();
    };
  }, [loadMyReports]);

  // --- Owner-only deletion (feature 35-A3) ------------------------------- //
  const [pendingDelete, setPendingDelete] = useState<MyCommunityReport | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteFeedback, setDeleteFeedback] = useState<
    { tone: "success" | "error"; text: string } | null
  >(null);

  async function confirmDelete() {
    if (!pendingDelete || deleting) return;
    setDeleting(true);
    setDeleteFeedback(null);
    const target = pendingDelete;
    try {
      const result = await communityApi.deleteReport(target.id);
      if (!mountedRef.current) return;
      if (!result.deleted) {
        // The server did not confirm deletion — never pretend success.
        setDeleteFeedback({ tone: "error", text: t("community.deleteError") });
        return;
      }
      setPendingDelete(null);
      setDeleteFeedback({ tone: "success", text: t("community.deleteSuccess") });
      // Refresh both the private list and the public alerts feed (an
      // approved report's alert is removed server-side).
      setMyReports((current) =>
        current ? current.filter((report) => report.id !== target.id) : current,
      );
      setAlertsReloadKey((key) => key + 1);
      loadMyReports();
    } catch (error) {
      if (!mountedRef.current) return;
      // 404 covers both "gone" and "not yours" — no ownership oracle.
      if (error instanceof ApiError && error.status === 404) {
        setDeleteFeedback({ tone: "error", text: t("community.deleteNotFound") });
      } else {
        setDeleteFeedback({ tone: "error", text: t("community.deleteError") });
      }
    } finally {
      if (mountedRef.current) setDeleting(false);
    }
  }

  // --- Submission form -------------------------------------------------- //
  const [formCategory, setFormCategory] = useState("");
  const [description, setDescription] = useState("");
  const [alias, setAlias] = useState("");
  const [formErrors, setFormErrors] = useState<FormErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitFeedback, setSubmitFeedback] = useState<
    { tone: "success" | "error"; text: string } | null
  >(null);

  function validate(): boolean {
    const errors: FormErrors = {};
    if (!formCategory) errors.category = t("community.validationCategory");
    const trimmed = description.trim();
    if (trimmed.length < 20) {
      errors.description = t("community.validationDescriptionShort");
    } else if (trimmed.length > 2000) {
      errors.description = t("community.validationDescriptionLong");
    }
    const trimmedAlias = alias.trim();
    if (trimmedAlias && !ALIAS_PATTERN.test(trimmedAlias)) {
      errors.alias = t("community.validationAlias");
    }
    setFormErrors(errors);
    return Object.keys(errors).length === 0;
  }

  async function submitReport(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;
    setSubmitFeedback(null);
    if (!validate()) return;
    setSubmitting(true);
    try {
      await communityApi.submitReport({
        category: formCategory,
        description: description.trim(),
        alias: alias.trim() || undefined,
      });
      if (!mountedRef.current) return;
      // Only a real server response reaches this point; the new report is
      // pending moderation until a moderator approves it.
      setSubmitFeedback({ tone: "success", text: t("community.submitSuccess") });
      setFormCategory("");
      setDescription("");
      setAlias("");
      setFormErrors({});
      loadMyReports();
    } catch (error) {
      if (!mountedRef.current) return;
      // The backend signals duplicates with HTTP 409 / code "conflict".
      if (isDuplicateReportError(error)) {
        setSubmitFeedback({ tone: "error", text: t("community.submitDuplicate") });
      } else if (isBackendNotConnected(error)) {
        setSubmitFeedback({
          tone: "error",
          text: t("community.notConnected"),
        });
      } else {
        setSubmitFeedback({ tone: "error", text: errorMessage(error) });
      }
    } finally {
      if (mountedRef.current) setSubmitting(false);
    }
  }

  const notConnected = alertsNotConnected;

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-slate-900">{t("community.title")}</h1>
        <p className="text-sm text-slate-600">{t("community.subtitle")}</p>
      </header>

      {notConnected ? (
        <Alert tone="info">{t("community.notConnected")}</Alert>
      ) : null}

      {/* --- Verified alerts ------------------------------------------- */}
      <section aria-labelledby="community-alerts-heading" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="community-alerts-heading" className="text-lg font-semibold text-slate-900">
              {t("community.alertsTitle")}
            </h2>
            <p className="text-xs text-slate-500">{t("community.alertsSubtitle")}</p>
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <div className="flex flex-col gap-1">
              <label htmlFor="alert-category" className="text-xs font-medium text-slate-600">
                {t("community.filterCategory")}
              </label>
              <select
                id="alert-category"
                value={category}
                onChange={(event) => {
                  setCategory(event.target.value);
                  setPage(1);
                }}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              >
                <option value="">{t("community.filterAll")}</option>
                {REPORT_CATEGORIES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor="alert-search" className="text-xs font-medium text-slate-600">
                {t("community.searchLabel")}
              </label>
              <input
                id="alert-search"
                type="search"
                value={search}
                placeholder={t("community.searchPlaceholder")}
                onChange={(event) => {
                  setSearch(event.target.value);
                  setPage(1);
                }}
                className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              />
            </div>
          </div>
        </div>

        {alertsLoading ? (
          <div className="space-y-2" aria-busy="true">
            {[0, 1].map((index) => (
              <div
                key={index}
                className="h-24 animate-pulse rounded-xl border border-slate-200 bg-slate-100"
              />
            ))}
          </div>
        ) : alertsError ? (
          <Alert tone="error">
            {alertsError}{" "}
            <button
              type="button"
              onClick={() => setAlertsReloadKey((key) => key + 1)}
              className="font-semibold underline"
            >
              {t("common.retry")}
            </button>
          </Alert>
        ) : alerts && alerts.items.length > 0 ? (
          <>
            <ul className="space-y-3">
              {alerts.items.map((alert) => (
                <AlertCard key={alert.id} alert={alert} />
              ))}
            </ul>
            <Pagination
              page={page}
              total={alerts.total}
              pageSize={PAGE_SIZE}
              disabled={alertsLoading}
              onPrev={() => setPage((current) => Math.max(1, current - 1))}
              onNext={() => setPage((current) => current + 1)}
            />
          </>
        ) : (
          <Card>
            {/* CC-005: alerts-specific empty-state body — the previous
                deleteOwnNote text belonged to the "Your reports" section. */}
            <EmptyState
              title={t("community.alertsEmpty")}
              body={t("community.alertsEmptyBody")}
            />
          </Card>
        )}
      </section>

      {/* --- Submission form ------------------------------------------- */}
      <section aria-labelledby="community-submit-heading">
        <Card>
          <CardHeader title={t("community.submitTitle")} />
          <p className="mb-4 text-sm text-slate-600">{t("community.submitIntro")}</p>
          <form onSubmit={submitReport} noValidate className="space-y-4">
            <div className="flex flex-col gap-1">
              <label htmlFor="report-category" className="text-sm font-medium text-slate-700">
                {t("community.categoryLabel")} <span aria-hidden="true">*</span>
              </label>
              <select
                id="report-category"
                value={formCategory}
                required
                aria-invalid={Boolean(formErrors.category)}
                aria-describedby={formErrors.category ? "report-category-error" : undefined}
                onChange={(event) => {
                  setFormCategory(event.target.value);
                  setSubmitFeedback(null);
                  setFormErrors((previous) => ({ ...previous, category: undefined }));
                }}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              >
                <option value="">—</option>
                {REPORT_CATEGORIES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
              {formErrors.category ? (
                <p id="report-category-error" className="text-xs text-red-700">
                  {formErrors.category}
                </p>
              ) : null}
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="report-description" className="text-sm font-medium text-slate-700">
                {t("community.descriptionLabel")} <span aria-hidden="true">*</span>
              </label>
              <p id="report-description-hint" className="text-xs text-slate-500">
                {t("community.descriptionHint")}
              </p>
              <textarea
                id="report-description"
                value={description}
                required
                rows={5}
                maxLength={2000}
                aria-invalid={Boolean(formErrors.description)}
                aria-describedby={
                  formErrors.description ? "report-description-error" : "report-description-hint"
                }
                onChange={(event) => {
                  setDescription(event.target.value);
                  setSubmitFeedback(null);
                  setFormErrors((previous) => ({ ...previous, description: undefined }));
                }}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              />
              <div className="flex items-center justify-between text-xs">
                {formErrors.description ? (
                  <p id="report-description-error" className="text-red-700">
                    {formErrors.description}
                  </p>
                ) : (
                  <span />
                )}
                <span className="text-slate-500">{description.trim().length}/2000</span>
              </div>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="report-alias" className="text-sm font-medium text-slate-700">
                {t("community.aliasLabel")}
              </label>
              <p id="report-alias-hint" className="text-xs text-slate-500">
                {t("community.aliasHint")}
              </p>
              <input
                id="report-alias"
                type="text"
                value={alias}
                maxLength={60}
                aria-invalid={Boolean(formErrors.alias)}
                aria-describedby={
                  formErrors.alias ? "report-alias-error" : "report-alias-hint"
                }
                onChange={(event) => {
                  setAlias(event.target.value);
                  setSubmitFeedback(null);
                  setFormErrors((previous) => ({ ...previous, alias: undefined }));
                }}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              />
              {formErrors.alias ? (
                <p id="report-alias-error" className="text-xs text-red-700">
                  {formErrors.alias}
                </p>
              ) : null}
            </div>

            <details className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <summary className="cursor-pointer font-medium text-slate-700">
                {t("community.privacyNoticeTitle")}
              </summary>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">
                {t("community.privacyNotice")}
              </p>
            </details>

            <div aria-live="polite">
              {submitFeedback ? (
                <Alert tone={submitFeedback.tone === "success" ? "success" : "error"}>
                  {submitFeedback.text}
                </Alert>
              ) : null}
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" variant="primary" loading={submitting} disabled={submitting}>
                {submitting ? t("community.submitting") : t("community.submitButton")}
              </Button>
              <p className="text-xs text-slate-500">{t("community.deleteOwnNote")}</p>
            </div>
          </form>
        </Card>
      </section>

      {/* --- My reports ------------------------------------------------- */}
      <section aria-labelledby="community-mine-heading" className="space-y-2">
        <h2 id="community-mine-heading" className="text-lg font-semibold text-slate-900">
          {t("community.myReportsTitle")}
        </h2>
        <div aria-live="polite">
          {deleteFeedback ? (
            <Alert tone={deleteFeedback.tone === "success" ? "success" : "error"}>
              {deleteFeedback.text}
            </Alert>
          ) : null}
        </div>
        {myReportsError ? (
          <Alert tone="error">{myReportsError}</Alert>
        ) : myReports === null ? (
          <p className="text-sm text-slate-500">{t("community.myReportsLoading")}</p>
        ) : myReports.length === 0 ? (
          <p className="text-sm text-slate-500">{t("community.myReportsEmpty")}</p>
        ) : (
          <ul className="space-y-2">
            {myReports.map((report) => (
              <li
                key={report.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-slate-800">
                    {categoryLabel(report.category)}
                  </p>
                  <p className="text-xs text-slate-500">
                    {t("moderation.itemSubmitted")}: {formatDateTime(report.submitted_at)}
                    {report.cluster_label
                      ? ` · ${report.cluster_label} (${t("community.alertCluster", { count: String(report.cluster_size ?? 1) })})`
                      : ""}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusChip status={report.status} />
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setDeleteFeedback(null);
                      setPendingDelete(report);
                    }}
                  >
                    {t("community.deleteButton")}
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Owner-only deletion with explicit confirmation (feature 35-A3).
          Success is shown only after the server confirms; a 404 (including
          non-owner attempts) is reported without leaking ownership. */}
      <Modal
        open={pendingDelete !== null}
        titleId="community-delete-title"
        onClose={() => (deleting ? undefined : setPendingDelete(null))}
      >
        {pendingDelete ? (
          <div className="space-y-4">
            <h2 id="community-delete-title" className="text-lg font-semibold text-slate-900">
              {t("community.confirmDeleteTitle")}
            </h2>
            <p className="text-sm text-slate-600">{t("community.confirmDeleteBody")}</p>
            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="secondary"
                disabled={deleting}
                onClick={() => setPendingDelete(null)}
              >
                {t("community.deleteCancel")}
              </Button>
              <Button
                type="button"
                variant="primary"
                loading={deleting}
                disabled={deleting}
                onClick={() => void confirmDelete()}
              >
                {t("community.deleteConfirm")}
              </Button>
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}