/**
 * Community Threat Radar + Live Threat Intelligence API client (Phase 5).
 *
 * CONTRACT SOURCE: docs/FEATURE_SPECIFICATIONS.md Module F (features 33-37)
 * and Module H (feature 39), with field shapes derived from the backend
 * persistence models (app/models/community.py, app/models/threat.py).
 * The backend routers are owned by OpenCode A; this client targets the
 * spec-defined endpoints and surfaces honest errors (including a
 * "not connected" state) when they are not yet implemented. No endpoint
 * shape here is invented beyond the approved specification.
 */

import { ApiError, apiBaseUrl, getCsrfToken } from "@/lib/api";

const SAFE_METHODS = new Set(["GET", "HEAD"]);

export type CommunityReportStatus = "pending" | "approved" | "rejected";
export type AlertSeverity = "low" | "medium" | "high" | "critical";
export type ThreatFreshness = "fresh" | "stale" | "unknown";
export type ThreatSourceState = "live" | "cached" | "sample" | "unavailable";

/** Submission categories (values are stable snake_case strings). */
export const REPORT_CATEGORIES = [
  { value: "impersonation", label: "Impersonation / fake identity" },
  { value: "payment_pressure", label: "Payment pressure / fake fees" },
  { value: "suspicious_links", label: "Suspicious links" },
  { value: "credential_request", label: "Credential or OTP request" },
  { value: "urgency", label: "Urgency / pressure tactics" },
  { value: "other", label: "Something else" },
] as const;

export interface ReportSubmission {
  category: string;
  description: string;
  alias?: string;
}

export interface ReportSubmissionResult {
  report_id: number;
  status: CommunityReportStatus;
  cluster_id?: number | null;
  message?: string;
}

export interface MyCommunityReport {
  id: number;
  category: string;
  status: CommunityReportStatus;
  submitted_at: string;
  cluster_label?: string | null;
  cluster_size?: number | null;
}

/** Owner-only deletion of a submission (backend feature 35-A3). */
export interface ReportDeletionResult {
  deleted: boolean;
}

/** Roles permitted to moderate and to refresh threat feeds (server-enforced). */
export function isModerationRole(role: string | undefined | null): boolean {
  return role === "moderator" || role === "admin";
}

/**
 * True when a submission failed because an equivalent report already
 * exists. The backend signals this with HTTP 409 / code "conflict"
 * (app.services.community raises ConflictError); the message is
 * localised client-side.
 */
export function isDuplicateReportError(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (error.status === 409 || error.code.includes("conflict"))
  );
}

/** True when a decision conflicts with an already-decided report (409). */
export function isDecisionConflictError(error: unknown): boolean {
  return isDuplicateReportError(error);
}

/** Human label for a submission category (single source: REPORT_CATEGORIES). */
export function categoryLabel(value: string): string {
  const match = REPORT_CATEGORIES.find((option) => option.value === value);
  return match ? match.label : value.replace(/_/g, " ");
}

/** A PUBLIC, approved alert — never an unverified pending report. */
export interface CommunityAlertItem {
  id: number;
  title: string;
  summary: string;
  severity: AlertSeverity;
  category: string;
  cluster_size: number;
  published_at: string;
  expires_at?: string | null;
  /** Backend-computed: alert is past its expiry and must be labelled stale. */
  stale: boolean;
}

export interface AlertPage {
  items: CommunityAlertItem[];
  total: number;
  page: number;
}

export interface ModerationQueueItem {
  id: number;
  alias: string;
  category: string;
  /** Redacted content only — originals are never stored or returned. */
  content_redacted: string;
  submitted_at: string;
  cluster_label?: string | null;
  cluster_size?: number | null;
}

export interface ModerationQueuePage {
  items: ModerationQueueItem[];
  total: number;
  page: number;
}

export interface ModerationDecisionResult {
  id: number;
  status: CommunityReportStatus;
  alert_id?: number | null;
}

export interface ThreatItemData {
  id: number;
  source: string;
  source_id: string;
  title: string;
  category: string;
  summary: string;
  advisory_url?: string | null;
  published_at?: string | null;
  fetched_at: string;
  freshness: ThreatFreshness;
  confidence: number;
  limitations?: string | null;
  educational_note?: string | null;
  /** True source state supplied by the backend (live/cached/sample/unavailable). */
  state: ThreatSourceState;
}

export interface ThreatItemPage {
  items: ThreatItemData[];
  total: number;
  page: number;
}

export interface ThreatStatus {
  provider_configured: boolean;
  mode: ThreatSourceState;
  last_refreshed_at?: string | null;
  ttl_minutes?: number | null;
  items_count: number;
}

/**
 * Honest machine-readable refresh outcomes (backend ThreatRefreshResult).
 * ONLY "ok" is a successful refresh; "no_provider", "throttled" and
 * "error" must never be presented as success.
 */
export type ThreatRefreshStatus = "ok" | "no_provider" | "throttled" | "error";

export interface ThreatRefreshResult {
  status: ThreatRefreshStatus | string;
  items_count: number;
  refreshed_at?: string | null;
}

/** True when the request failed because the Phase 5 backend is not (yet)
 *  connected: a missing route (404) or an unreachable API. Callers render
 *  an honest "not connected" state instead of fake data or fake success. */
export function isBackendNotConnected(error: unknown): boolean {
  if (error instanceof ApiError) {
    return error.status === 404 || error.status === 0;
  }
  return false;
}

async function communityRequest<T>(
  path: string,
  options: { method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  const csrf = getCsrfToken();
  if (!SAFE_METHODS.has(method) && csrf) {
    headers["X-CSRF-Token"] = csrf;
  }

  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl()}${path}`, {
      method,
      credentials: "include",
      cache: "no-store",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new ApiError(0, {
      code: "network.error",
      message: "Could not reach the CyberCircle API.",
      details: [],
      request_id: null,
    });
  }

  if (!response.ok) {
    let payload = {
      code: "http.error",
      message: `The request failed (HTTP ${response.status}).`,
      details: [] as Array<{ field: string | null; issue: string }>,
      request_id: response.headers.get("X-Request-ID"),
    };
    try {
      const body = (await response.json()) as {
        error?: {
          code?: string;
          message?: string;
          details?: unknown;
          request_id?: string | null;
        };
      };
      if (body?.error?.message) {
        payload = {
          code: body.error.code ?? "http.error",
          message: body.error.message,
          details: Array.isArray(body.error.details)
            ? (body.error.details as Array<{ field: string | null; issue: string }>)
            : [],
          request_id: body.error.request_id ?? null,
        };
      }
    } catch {
      // keep the generic payload
    }
    throw new ApiError(response.status, payload);
  }

  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError(response.status, {
      code: "malformed.response",
      message: "The server returned an unexpected response. Please try again.",
      details: [],
      request_id: null,
    });
  }
}

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === "") continue;
    // The backend enforces q: min_length=2 — never send a shorter query.
    if (key === "q" && String(value).trim().length < 2) continue;
    search.set(key, String(value));
  }
  const suffix = search.toString();
  return suffix ? `?${suffix}` : "";
}

export const communityApi = {
  /** Feature 33: submit a community report (alias-based, PII redacted server-side). */
  submitReport: (submission: ReportSubmission) =>
    communityRequest<ReportSubmissionResult>("/community/reports", {
      method: "POST",
      body: submission,
    }),

  /** Feature 35: the caller's own submissions with their public status. */
  myReports: (signal?: AbortSignal) =>
    communityRequest<{ reports: MyCommunityReport[] }>("/community/reports/mine", {
      signal,
    }),

  /**
   * Feature 35-A3: owner-only deletion of a submission. The backend
   * returns 404 for non-owners (no existence oracle); deleting an
   * approved report also removes its public alert server-side.
   */
  deleteReport: (reportId: number) =>
    communityRequest<ReportDeletionResult>(
      `/community/reports/${reportId}`,
      { method: "DELETE", body: { confirm: true } },
    ),

  /** Feature 37: PUBLIC verified alerts only (approved items, with cluster
   *  size, category and staleness). Safe filtering/pagination params. */
  alerts: (
    params: { page?: number; category?: string; q?: string } = {},
    signal?: AbortSignal,
  ) =>
    communityRequest<AlertPage>(`/community/alerts${query(params)}`, { signal }),

  /** Feature 36: moderator queue (server enforces the role). */
  moderationQueue: (
    params: { page?: number; status?: string } = {},
    signal?: AbortSignal,
  ) =>
    communityRequest<ModerationQueuePage>(
      `/community/moderation/queue${query(params)}`,
      { signal },
    ),

  /** Feature 36: approve/reject with an optional note (idempotent, audited). */
  moderate: (reportId: number, action: "approve" | "reject", note?: string) =>
    communityRequest<ModerationDecisionResult>(
      `/community/moderation/${reportId}/decision`,
      { method: "POST", body: { action, note: note ?? null } },
    ),

  /** Feature 39: ingested threat intelligence items with true source state. */
  threatItems: (
    params: { page?: number; category?: string; freshness?: string; q?: string } = {},
    signal?: AbortSignal,
  ) =>
    communityRequest<ThreatItemPage>(`/threats/items${query(params)}`, { signal }),

  /** Feature 39: provider/source state (live/cached/sample/unavailable). */
  threatStatus: (signal?: AbortSignal) =>
    communityRequest<ThreatStatus>("/threats/status", { signal }),

  /** Feature 39 A1: moderator/admin-gated manual refresh (throttled
   *  server-side). The returned status is honest: only "ok" means the
   *  refresh actually ran. */
  refreshThreats: () =>
    communityRequest<ThreatRefreshResult>("/threats/refresh", {
      method: "POST",
    }),
};