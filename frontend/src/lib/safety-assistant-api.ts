/**
 * CyberCircle Safety Assistant API client (feature 40).
 *
 * CONTRACT SOURCE (verified against the backend on 2026-12-20, read-only):
 * - backend/app/api/v1/safety_assistant.py — POST /safety-assistant/ask
 *   (session auth via get_auth; CSRF enforced by global middleware).
 * - backend/app/services/safety_assistant/schemas.py — request/response
 *   shapes (extra fields forbidden; question 1–1000 chars; topic ≤ 60 chars).
 * - backend/app/services/safety_assistant/topics.py — recognised topics.
 * - backend/app/services/safety_assistant/service.py — status semantics:
 *   "ok" (AI answered), "unavailable" (provider not configured; the answer
 *   field then holds deterministic general guidance), "error" (failed/
 *   paused/limited; the answer field holds deterministic general guidance).
 *
 * The client mirrors lib/api.ts conventions: httpOnly session cookie,
 * in-memory CSRF header on unsafe requests, normalised ApiError envelopes,
 * and sanitized malformed 2xx responses. It NEVER talks to any AI provider
 * directly — NVIDIA communication stays server-side.
 */

import { type ApiErrorDetail, ApiError, apiBaseUrl, getCsrfToken } from "@/lib/api";

const SAFE_METHODS = new Set(["GET", "HEAD"]);

const NETWORK_MESSAGE =
  "Could not reach the CyberCircle API. Check that the backend is running.";

/** Server-validated topic keys (topics.py TOPICS) + UI labels below. */
export const ASSISTANT_TOPICS = [
  "suspicious_messages",
  "suspicious_links",
  "account_security",
  "privacy",
  "cyberbullying",
  "safe_reporting",
  "general",
] as const;

export type AssistantTopic = (typeof ASSISTANT_TOPICS)[number];

/** Honest backend status values. Unknown values are treated as failures. */
export type AssistantStatus = "ok" | "unavailable" | "error";

export interface SafetyAssistantAskInput {
  /** 1–1000 characters after trimming. */
  question: string;
  /** Optional topic hint; the server ignores unrecognised values. */
  topic?: AssistantTopic | null;
}

export interface SafetyAssistantResult {
  answer: string;
  topic: string | null;
  status: string;
  message: string;
}

/** True when the backend status field is one of the honest values. */
export function isAssistantStatus(status: string): status is AssistantStatus {
  return status === "ok" || status === "unavailable" || status === "error";
}

async function assistantRequest<T>(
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
      message: NETWORK_MESSAGE,
      details: [],
      request_id: null,
    });
  }

  if (!response.ok) {
    let payload: {
      code: string;
      message: string;
      details: ApiErrorDetail[];
      request_id: string | null;
    } = {
      code: "http.error",
      message: `The request failed (HTTP ${response.status}).`,
      details: [],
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
            ? (body.error.details as ApiErrorDetail[])
            : [],
          request_id: body.error.request_id ?? null,
        };
      }
    } catch {
      // keep the generic payload — never leak response bytes
    }
    throw new ApiError(response.status, payload);
  }

  try {
    return (await response.json()) as T;
  } catch {
    // A 2xx response with unparseable JSON is a server/transport defect —
    // surface it as a sanitized API error (no fake success).
    throw new ApiError(response.status, {
      code: "malformed.response",
      message: "The server returned an unexpected response. Please try again.",
      details: [],
      request_id: null,
    });
  }
}

export const safetyAssistantApi = {
  /** Feature 40: ask the safety assistant one question. */
  ask: (input: SafetyAssistantAskInput, signal?: AbortSignal) =>
    assistantRequest<SafetyAssistantResult>("/safety-assistant/ask", {
      method: "POST",
      body: {
        question: input.question,
        topic: input.topic ?? null,
      },
      signal,
    }),
};