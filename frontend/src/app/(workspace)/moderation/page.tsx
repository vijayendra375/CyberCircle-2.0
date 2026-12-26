"use client";

import { useEffect, useRef, useState } from "react";

import { Pagination } from "@/components/community/Pagination";
import { useAuth } from "@/components/providers/AuthProvider";
import { ModerationDenied } from "@/components/layout/ComingSoon";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/Feedback";
import { Modal } from "@/components/ui/Modal";
import {
  communityApi,
  isBackendNotConnected,
  isDecisionConflictError,
  isModerationRole,
  type ModerationQueueItem,
} from "@/lib/community-api";
import { errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

/**
 * Moderation workspace (feature 36, moderator/admin only).
 *
 * The UI is a convenience layer: the API enforces the role on every
 * moderation endpoint and audit-logs each decision. Consequential actions
 * (approve/reject) require confirmation. A failed decision is reported as
 * failed — success is never simulated. Redacted content only; originals
 * are never stored or shown.
 */

// Matches the backend's fixed page size for the moderation queue
// (app/services/community.py: PAGE_SIZE = 20); the page number is sent
// straight to the server, so the UI must count the same page size.
const PAGE_SIZE = 20;

type PendingAction = { item: ModerationQueueItem; action: "approve" | "reject" } | null;

export default function ModerationPage() {
  const { user } = useAuth();

  // The UI gate is a convenience; the API enforces the role on every
  // moderation endpoint (require_role → 403 + audit).
  if (!user || !isModerationRole(user.role)) {
    return <ModerationDenied />;
  }

  return <ModerationWorkspace />;
}

function ModerationWorkspace() {
  const { t } = useI18n();
  const [queue, setQueue] = useState<ModerationQueueItem[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notConnected, setNotConnected] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [note, setNote] = useState("");
  const [pendingAction, setPendingAction] = useState<PendingAction>(null);
  const [deciding, setDeciding] = useState(false);
  const [decisionFeedback, setDecisionFeedback] = useState<
    { tone: "success" | "error"; text: string } | null
  >(null);
  const mountedRef = useRef(true);
  const decidingRef = useRef(false);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    // Stale-while-revalidate: initial skeleton comes from the initial
    // state; page changes keep the current queue visible meanwhile.
    communityApi
      .moderationQueue({ page, status: "pending" }, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setQueue(response.items);
        setTotal(response.total);
        setNotConnected(false);
        setError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        if (isBackendNotConnected(error)) {
          setNotConnected(true);
          setQueue([]);
          setTotal(0);
          setError(null);
        } else {
          setError(errorMessage(error));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [page, reloadKey]);

  function openItem(item: ModerationQueueItem) {
    if (decidingRef.current) return;
    setExpandedId((current) => (current === item.id ? null : item.id));
    setNote("");
    setDecisionFeedback(null);
  }

  async function confirmDecision() {
    if (!pendingAction || decidingRef.current) return;
    decidingRef.current = true;
    setDeciding(true);
    setDecisionFeedback(null);
    try {
      const result = await communityApi.moderate(
        pendingAction.item.id,
        pendingAction.action,
        note.trim() || undefined,
      );
      if (!mountedRef.current) return;
      setDecisionFeedback({
        tone: "success",
        text:
          pendingAction.action === "approve"
            ? t("moderation.decisionApproved")
            : t("moderation.decisionRejected"),
      });
      // Remove the decided item from the visible queue immediately; the
      // server remains the source of truth (idempotent decisions).
      setQueue((current) =>
        current ? current.filter((item) => item.id !== result.id) : current,
      );
      setTotal((current) => Math.max(0, current - 1));
      setPendingAction(null);
      setExpandedId(null);
      setNote("");
    } catch (error) {
      if (!mountedRef.current) return;
      // Honest failure: nothing is presented as recorded. A 409 means the
      // report was already decided (idempotent/conflict rules server-side).
      if (isDecisionConflictError(error)) {
        setDecisionFeedback({
          tone: "error",
          text: t("moderation.decisionConflict"),
        });
        // The queue entry is stale; close the dialog and refetch the
        // server-authoritative queue so the decided item disappears.
        setPendingAction(null);
        setReloadKey((key) => key + 1);
      } else {
        setDecisionFeedback({ tone: "error", text: t("moderation.decisionError") });
      }
      void error;
    } finally {
      decidingRef.current = false;
      if (mountedRef.current) setDeciding(false);
    }
  }

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-slate-900">{t("moderation.title")}</h1>
        <p className="text-sm text-slate-600">{t("moderation.subtitle")}</p>
        <p className="text-xs text-slate-500">{t("moderation.roleNote")}</p>
      </header>

      {notConnected ? (
        <Alert tone="info">{t("community.notConnected")}</Alert>
      ) : null}

      <div aria-live="polite">
        {decisionFeedback ? (
          <Alert tone={decisionFeedback.tone === "success" ? "success" : "error"}>
            {decisionFeedback.text}
          </Alert>
        ) : null}
      </div>

      <section aria-labelledby="moderation-queue-heading" className="space-y-3">
        <h2 id="moderation-queue-heading" className="text-lg font-semibold text-slate-900">
          {t("moderation.queueTitle")}
        </h2>

        {loading ? (
          <div className="space-y-2" aria-busy="true">
            {[0, 1, 2].map((index) => (
              <div
                key={index}
                className="h-20 animate-pulse rounded-xl border border-slate-200 bg-slate-100"
              />
            ))}
          </div>
        ) : error ? (
          <Alert tone="error">
            {error}{" "}
            <button
              type="button"
              onClick={() => setReloadKey((key) => key + 1)}
              className="font-semibold underline"
            >
              {t("common.retry")}
            </button>
          </Alert>
        ) : queue && queue.length > 0 ? (
          <>
            <ul className="space-y-3">
              {queue.map((item) => (
                <li key={item.id} className="rounded-xl border border-slate-200 bg-white">
                  <div className="flex flex-wrap items-center justify-between gap-2 p-4">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-slate-900">
                          {item.category.replace(/_/g, " ")}
                        </span>
                        <Badge tone="medium">
                          {t("community.statusPending")}
                        </Badge>
                        {item.cluster_label ? (
                          <Badge tone="neutral" wrap>
                            {item.cluster_label} · {item.cluster_size ?? 1}
                          </Badge>
                        ) : null}
                      </div>
                      <p className="mt-1 break-words text-xs text-slate-500">
                        {t("moderation.itemAlias")}: {item.alias} ·{" "}
                        {t("moderation.itemSubmitted")}: {formatDateTime(item.submitted_at)}
                      </p>
                    </div>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      aria-expanded={expandedId === item.id}
                      disabled={deciding}
                      onClick={() => openItem(item)}
                    >
                      {expandedId === item.id ? "Hide" : "Review"}
                    </Button>
                  </div>

                  {expandedId === item.id ? (
                    <div className="border-t border-slate-100 p-4">
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                        {t("moderation.itemContent")}
                      </h3>
                      <p className="mt-1 whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 text-sm text-slate-800">
                        {item.content_redacted}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {t("moderation.redactionNote")}
                      </p>

                      <div className="mt-3 flex flex-col gap-1">
                        <label
                          htmlFor={`note-${item.id}`}
                          className="text-xs font-medium text-slate-600"
                        >
                          {t("moderation.noteLabel")}
                        </label>
                        <textarea
                          id={`note-${item.id}`}
                          value={note}
                          rows={2}
                          maxLength={500}
                          aria-describedby={`note-${item.id}-hint`}
                          onChange={(event) => setNote(event.target.value)}
                          className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
                        />
                        <p id={`note-${item.id}-hint`} className="text-xs text-slate-500">
                          {t("moderation.noteHint")}
                        </p>
                      </div>

                      <div className="mt-3 flex flex-wrap gap-2">
                        <Button
                          type="button"
                          variant="primary"
                          size="sm"
                          onClick={() => setPendingAction({ item, action: "approve" })}
                        >
                          {t("moderation.approve")}
                        </Button>
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          onClick={() => setPendingAction({ item, action: "reject" })}
                        >
                          {t("moderation.reject")}
                        </Button>
                      </div>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              total={total}
              pageSize={PAGE_SIZE}
              disabled={loading || deciding}
              onPrev={() => setPage((current) => Math.max(1, current - 1))}
              onNext={() => setPage((current) => current + 1)}
            />
          </>
        ) : (
          <Card>
            <EmptyState title={t("moderation.queueEmpty")} body={t("moderation.roleNote")} />
          </Card>
        )}
      </section>

      {/* Confirmation before consequential actions. */}
      <Modal
        open={pendingAction !== null}
        titleId="moderation-confirm-title"
        onClose={() => (deciding ? undefined : setPendingAction(null))}
      >
        {pendingAction ? (
          <div className="space-y-4">
            <h2 id="moderation-confirm-title" className="text-lg font-semibold text-slate-900">
              {pendingAction.action === "approve"
                ? t("moderation.confirmApproveTitle")
                : t("moderation.confirmRejectTitle")}
            </h2>
            <p className="text-sm text-slate-600">
              {pendingAction.action === "approve"
                ? t("moderation.confirmApproveBody")
                : t("moderation.confirmRejectBody")}
            </p>
            <div aria-live="polite">
              {decisionFeedback?.tone === "error" ? (
                <Alert tone="error">{decisionFeedback.text}</Alert>
              ) : null}
            </div>
            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="secondary"
                disabled={deciding}
                onClick={() => setPendingAction(null)}
              >
                {t("moderation.confirmCancel")}
              </Button>
              <Button
                type="button"
                variant="primary"
                loading={deciding}
                disabled={deciding}
                onClick={() => void confirmDecision()}
              >
                {deciding ? t("moderation.processing") : t("moderation.confirmAction")}
              </Button>
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}