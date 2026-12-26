/**
 * Typed API client for the CyberCircle backend.
 *
 * - Sends the httpOnly session cookie (credentials: "include").
 * - Keeps the CSRF token in memory only (never localStorage) and attaches it to
 *   every unsafe request through the X-CSRF-Token header.
 * - Normalises the backend's error envelope into ApiError.
 */

import type {
  ActivityPage,
  AuthResponse,
  CompareMessagesRequest,
  CompareResponse,
  CompareUrlsRequest,
  DashboardSummary,
  DeleteDataResult,
  ExplainResult,
  LoginInput,
  MessageScanCreate,
  PrivacyOverview,
  PrivacySettings,
  PrivacyUpdate,
  Profile,
  ProfileUpdate,
  RegisterInput,
  ScanCreateResponse,
  ScanDetail,
  ScanGraph,
  SearchResponse,
  SearchResultType,
  UrlScanCreate,
  User,
  VerificationPending,
} from "./types";

export const DEFAULT_API_BASE = "http://localhost:8000/api/v1";
export const DEFAULT_REQUEST_TIMEOUT_MS = 15_000;

export function apiBaseUrl(): string {
  // On Vercel, route browser requests through the frontend origin. This keeps
  // session cookies first-party and avoids cross-origin browser/CORS failures.
  if (process.env.NEXT_PUBLIC_API_PROXY === "true") return "/api/v1";

  const configured = process.env.NEXT_PUBLIC_API_BASE_URL;
  return (configured && configured.trim() ? configured.trim() : DEFAULT_API_BASE).replace(
    /\/+$/,
    "",
  );
}

export interface ApiErrorDetail {
  field: string | null;
  issue: string;
}

export interface ApiErrorPayload {
  code: string;
  message: string;
  details: ApiErrorDetail[];
  request_id: string | null;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: ApiErrorDetail[];
  readonly requestId: string | null;

  constructor(status: number, payload: ApiErrorPayload) {
    super(payload.message);
    this.name = "ApiError";
    this.status = status;
    this.code = payload.code;
    this.details = payload.details;
    this.requestId = payload.request_id;
  }

  /** First error message per field, convenient for inline form errors. */
  fieldErrors(): Record<string, string> {
    const result: Record<string, string> = {};
    for (const detail of this.details) {
      if (detail.field && !(detail.field in result)) {
        result[detail.field] = detail.issue;
      }
    }
    return result;
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

/**
 * Human-readable message for any thrown value. Only sanitized `ApiError`
 * messages (produced by this client or a known HTTP envelope) are surfaced;
 * raw runtime errors (TypeError, SyntaxError, etc.) may contain internal
 * details and are replaced with a generic message.
 */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError && error.message) return error.message;
  return "Something went wrong. Please try again.";
}

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

export function getCsrfToken(): string | null {
  return csrfToken;
}

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
}

const NETWORK_ERROR: ApiErrorPayload = {
  code: "network.error",
  message: "Could not reach the CyberCircle API. Check that the backend is running.",
  details: [],
  request_id: null,
};

const MALFORMED_RESPONSE: ApiErrorPayload = {
  code: "malformed.response",
  message: "The server returned an unexpected response. Please try again.",
  details: [],
  request_id: null,
};

async function parseErrorPayload(response: Response): Promise<ApiErrorPayload> {
  try {
    const payload = (await response.json()) as { error?: Partial<ApiErrorPayload> };
    if (payload && payload.error && typeof payload.error.message === "string") {
      return {
        code: payload.error.code ?? "http.error",
        message: payload.error.message,
        details: Array.isArray(payload.error.details) ? payload.error.details : [],
        request_id: payload.error.request_id ?? null,
      };
    }
  } catch {
    // fall through to the generic message
  }
  return {
    code: "http.error",
    message: `The request failed (HTTP ${response.status}).`,
    details: [],
    request_id: response.headers.get("X-Request-ID"),
  };
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (!SAFE_METHODS.has(method) && csrfToken) {
    headers["X-CSRF-Token"] = csrfToken;
  }

  let response: Response;
  const timeoutSignal = AbortSignal.timeout(options.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS);
  const requestSignal = options.signal ? AbortSignal.any([options.signal, timeoutSignal]) : timeoutSignal;
  try {
    response = await fetch(`${apiBaseUrl()}${path}`, {
      method,
      credentials: "include",
      cache: "no-store",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: requestSignal,
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    if (error instanceof Error && error.name === "TimeoutError") throw new ApiError(0, { ...NETWORK_ERROR, code: "timeout.error", message: "The request timed out. Please try again." });
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new ApiError(0, NETWORK_ERROR);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorPayload(response));
  }

  try {
    const payload: unknown = await response.json();
    if (!payload || typeof payload !== "object" || Array.isArray(payload)) throw new ApiError(response.status, MALFORMED_RESPONSE);
    return payload as T;
  } catch {
    // Never leak JSON parse errors (SyntaxError) to the UI.
    throw new ApiError(response.status, MALFORMED_RESPONSE);
  }
}

async function downloadBlob(path: string, signal?: AbortSignal): Promise<Blob> {
  let response: Response;
  const timeoutSignal = AbortSignal.timeout(DEFAULT_REQUEST_TIMEOUT_MS);
  const requestSignal = signal ? AbortSignal.any([signal, timeoutSignal]) : timeoutSignal;
  try {
    response = await fetch(`${apiBaseUrl()}${path}`, {
      method: "GET",
      credentials: "include",
      cache: "no-store",
      headers: { Accept: "application/json" },
      signal: requestSignal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    if (error instanceof Error && error.name === "TimeoutError") throw new ApiError(0, { ...NETWORK_ERROR, code: "timeout.error", message: "The download timed out. Please try again." });
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new ApiError(0, NETWORK_ERROR);
  }
  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorPayload(response));
  }
  try {
    return await response.blob();
  } catch {
    throw new ApiError(response.status, MALFORMED_RESPONSE);
  }
}

export const api = {
  auth: {
    me: (signal?: AbortSignal) => request<AuthResponse>("/auth/me", { signal }),
    login: (input: LoginInput) =>
      request<AuthResponse>("/auth/login", { method: "POST", body: input }),
    register: (input: RegisterInput) =>
      request<VerificationPending>("/auth/register", { method: "POST", body: input }),
    verifyEmail: (token: string) =>
      request<AuthResponse>("/auth/verify-email", { method: "POST", body: { token } }),
    resendVerification: (email: string) =>
      request<VerificationPending>("/auth/resend-verification", {
        method: "POST",
        body: { email },
      }),
    logout: () => request<void>("/auth/logout", { method: "POST" }),
  },
  dashboard: {
    summary: (signal?: AbortSignal) =>
      request<DashboardSummary>("/dashboard/summary", { signal }),
  },
  profile: {
    get: (signal?: AbortSignal) => request<Profile>("/profile", { signal }),
    update: (input: ProfileUpdate) =>
      request<Profile>("/profile", { method: "PATCH", body: input }),
  },
  privacy: {
    get: (signal?: AbortSignal) => request<PrivacyOverview>("/privacy", { signal }),
    update: (input: PrivacyUpdate) =>
      request<PrivacySettings>("/privacy", { method: "PUT", body: input }),
    exportData: (signal?: AbortSignal) => downloadBlob("/privacy/export", signal),
    remove: () =>
      request<DeleteDataResult>("/privacy/delete", {
        method: "POST",
        body: { confirm: true },
      }),
  },
  activity: {
    list: (options: { cursor?: string | null; limit?: number } = {}, signal?: AbortSignal) => {
      const params = new URLSearchParams();
      if (options.limit !== undefined) params.set("limit", String(options.limit));
      if (options.cursor) params.set("cursor", options.cursor);
      const query = params.toString();
      return request<ActivityPage>(`/activity${query ? `?${query}` : ""}`, { signal });
    },
  },
  search: {
    query: (q: string, type: SearchResultType = "all", signal?: AbortSignal) => {
      const params = new URLSearchParams({ q });
      if (type !== "all") params.set("type", type);
      return request<SearchResponse>(`/search?${params.toString()}`, { signal });
    },
  },
  scans: {
    get: (id: number | string, signal?: AbortSignal) =>
      request<ScanDetail>(`/scans/${encodeURIComponent(String(id))}`, { signal }),
    graph: (id: number | string, signal?: AbortSignal) =>
      request<ScanGraph>(`/scans/${encodeURIComponent(String(id))}/graph`, { signal }),
    explain: (id: number | string, signal?: AbortSignal) =>
      request<ExplainResult>(`/scans/${encodeURIComponent(String(id))}/explain`, {
        method: "POST",
        signal,
      }),
    createMessage: (input: MessageScanCreate) =>
      request<ScanCreateResponse>("/scans/message", { method: "POST", body: input }),
    createUrl: (input: UrlScanCreate) =>
      request<ScanCreateResponse>("/scans/url", { method: "POST", body: input }),
    compareMessages: (input: CompareMessagesRequest, signal?: AbortSignal) =>
      request<CompareResponse>("/scans/compare/messages", {
        method: "POST",
        body: input,
        signal,
      }),
    compareUrls: (input: CompareUrlsRequest, signal?: AbortSignal) =>
      request<CompareResponse>("/scans/compare/urls", {
        method: "POST",
        body: input,
        signal,
      }),
  },
};

export type { User };