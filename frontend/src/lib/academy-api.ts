/**
 * Academy API client (Phase 4).
 *
 * Kept separate from lib/api.ts (shared core client) so the Academy
 * surface stays additive: it reuses the exported base-URL, CSRF and
 * ApiError primitives and mirrors the same fetch/error conventions.
 * English-only content; no submitted phrase is ever sent anywhere except
 * the scenario check endpoint (bounded, never stored server-side).
 */

import { type ApiErrorDetail, ApiError, apiBaseUrl, getCsrfToken } from "@/lib/api";

const SAFE_METHODS = new Set(["GET", "HEAD"]);

const NETWORK_MESSAGE =
  "Could not reach the CyberCircle API. Check that the backend is running.";

export interface AcademyLesson {
  slug: string;
  title: string;
  module: string;
  difficulty: number;
  duration_min: number;
  objectives: string[] | null;
  status: "not_started" | "in_progress" | "completed";
}

export interface AcademyLessonDetail extends AcademyLesson {
  content: string;
}

export interface AcademyQuizQuestion {
  id: number;
  topic: string;
  difficulty: number;
  prompt: string;
  options: string[];
}

export interface AcademyQuizResponse {
  questions: AcademyQuizQuestion[];
  adaptive: boolean;
  selection: {
    recent_scan_topics: string[];
    topic_order: string[];
    difficulty_targets: Record<string, number>;
    rationale: string;
  } | null;
}

export interface AcademyQuizAnswer {
  question_id: number;
  chosen_option: number;
  correct: boolean;
  correct_option: number;
  explanation: string;
}

export interface AcademyTopicAccuracy {
  topic: string;
  attempts: number;
  correct: number;
  accuracy: number;
}

export interface AcademyProgress {
  lessons_completed: number;
  lessons_in_progress: number;
  lessons_total: number;
  percent: number;
  topics: AcademyTopicAccuracy[];
  quiz_attempts: number;
  scenarios_completed: number;
  areas_to_review: string[];
}

export interface AcademyScenario {
  slug: string;
  title: string;
  kind: "suspicious" | "genuine";
  situation: string;
}

export interface AcademyScenarioDetail extends AcademyScenario {
  channel: string;
  text: string;
  marking_prompt: string;
  decision: {
    question: string;
    options: string[];
    correct_index: number;
    rationale: string;
  };
  safe_next_steps: string[];
}

export interface AcademyScenarioCheck {
  slug: string;
  title: string;
  kind: string;
  risk_level: string;
  risk_score: number;
  findings: Array<{
    rule_id: string;
    title: string;
    category: string;
    severity: string;
    weight: number;
  }>;
  caught: string[];
  missed: Array<{ rule_id: string; title: string; description: string }>;
  wrong_flags: string[];
  decision: { chosen: number; correct: boolean; rationale: string } | null;
  safe_next_steps: string[];
  teaching_text: string;
}

export interface LearnMapping {
  scan_id: number;
  categories: string[];
  lessons: AcademyLesson[];
  quiz_topics: string[];
  general: boolean;
}

async function academyRequest<T>(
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
        error?: { code?: string; message?: string; details?: unknown; request_id?: string | null };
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
      // keep the generic payload
    }
    throw new ApiError(response.status, payload);
  }

  try {
    return (await response.json()) as T;
  } catch {
    // A 2xx response with unparseable JSON is a server/transport defect —
    // surface it as a sanitized API error instead of crashing the caller
    // with a raw SyntaxError (never leak response bytes to the UI).
    throw new ApiError(response.status, {
      code: "malformed.response",
      message: "The server returned an unexpected response. Please try again.",
      details: [],
      request_id: null,
    });
  }
}

export const academyApi = {
  lessons: (signal?: AbortSignal) =>
    academyRequest<{ lessons: AcademyLesson[] }>("/academy/lessons", { signal }),
  lesson: (slug: string, signal?: AbortSignal) =>
    academyRequest<AcademyLessonDetail>(
      `/academy/lessons/${encodeURIComponent(slug)}`,
      { signal },
    ),
  markProgress: (slug: string, status: "in_progress" | "completed") =>
    academyRequest<AcademyLesson>(`/academy/lessons/${encodeURIComponent(slug)}/progress`, {
      method: "POST",
      body: { status },
    }),
  quiz: (params: { topic?: string; count?: number } = {}, signal?: AbortSignal) => {
    const query = new URLSearchParams();
    if (params.topic) query.set("topic", params.topic);
    if (params.count) query.set("count", String(params.count));
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return academyRequest<AcademyQuizResponse>(`/academy/quiz${suffix}`, { signal });
  },
  answerQuiz: (questionId: number, chosenOption: number) =>
    academyRequest<AcademyQuizAnswer>("/academy/quiz/answer", {
      method: "POST",
      body: { question_id: questionId, chosen_option: chosenOption },
    }),
  progress: (signal?: AbortSignal) =>
    academyRequest<AcademyProgress>("/academy/progress", { signal }),
  scenarios: (signal?: AbortSignal) =>
    academyRequest<{ scenarios: AcademyScenario[] }>("/academy/scenarios", { signal }),
  scenario: (slug: string, signal?: AbortSignal) =>
    academyRequest<AcademyScenarioDetail>(
      `/academy/scenarios/${encodeURIComponent(slug)}`,
      { signal },
    ),
  checkScenario: (
    slug: string,
    markedPhrases: string[],
    decisionChoice?: number | null,
  ) =>
    academyRequest<AcademyScenarioCheck>(
      `/academy/scenarios/${encodeURIComponent(slug)}/check`,
      {
        method: "POST",
        body: {
          marked_phrases: markedPhrases,
          decision_choice: decisionChoice ?? null,
        },
      },
    ),
  scanLearn: (scanId: number | string, signal?: AbortSignal) =>
    academyRequest<LearnMapping>(`/scans/${encodeURIComponent(String(scanId))}/learn`, {
      signal,
    }),
};