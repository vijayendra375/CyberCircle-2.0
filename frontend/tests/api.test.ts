import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, apiBaseUrl, getCsrfToken, setCsrfToken } from "@/lib/api";

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("NEXT_PUBLIC_API_PROXY", "false");
  setCsrfToken(null);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  setCsrfToken(null);
});

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function errorResponse(status: number, code: string, message: string, details: unknown[] = []) {
  return jsonResponse(
    { error: { code, message, details, request_id: "req-123" } },
    status,
  );
}

function lastCall(): { url: string; init: RequestInit } {
  const call = fetchMock.mock.calls.at(-1);
  if (!call) throw new Error("fetch was not called");
  return { url: String(call[0]), init: (call[1] ?? {}) as RequestInit };
}

function headersOf(init: RequestInit): Record<string, string> {
  return (init.headers ?? {}) as Record<string, string>;
}

describe("API client", () => {
  it("uses a same-origin API path when the deployment proxy is enabled", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_PROXY", "true");
    expect(apiBaseUrl()).toBe("/api/v1");
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await api.auth.me();
    expect(lastCall().url).toBe("/api/v1/auth/me");
  });

  it("attaches the in-memory CSRF token to unsafe requests only", async () => {
    setCsrfToken("csrf-token-1");
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        user: {
          id: 1,
          email: "a@example.org",
          display_name: "Asha",
          role: "student",
          preferred_language: "en",
          created_at: "2026-03-15T10:30:00Z",
        },
        privacy: {
          ai_explanations_enabled: true,
          community_sharing: false,
          retention_months: 12,
          updated_at: "2026-03-15T10:30:00Z",
        },
        learning: {
          completed: 2,
          in_progress: 1,
          total: 7,
          percent: 29,
          quiz_accuracy: 66.7,
        },
      }),
    );

    await api.profile.update({ display_name: "Asha" });
    const patchCall = lastCall();
    expect(patchCall.url).toBe("http://localhost:8000/api/v1/profile");
    expect(patchCall.init.method).toBe("PATCH");
    expect(patchCall.init.credentials).toBe("include");
    expect(headersOf(patchCall.init)["X-CSRF-Token"]).toBe("csrf-token-1");
    expect(JSON.parse(String(patchCall.init.body))).toEqual({ display_name: "Asha" });

    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await api.profile.get();
    const getCall = lastCall();
    expect(getCall.init.method).toBe("GET");
    expect(headersOf(getCall.init)["X-CSRF-Token"]).toBeUndefined();
    expect(generateCsrfHeaderPresence(getCall.init)).toBe(false);
  });

  it("omits the CSRF header when no token is held", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        ai_explanations_enabled: true,
        community_sharing: false,
        retention_months: 12,
        updated_at: "2026-03-15T10:30:00Z",
      }),
    );
    await api.privacy.update({
      ai_explanations_enabled: true,
      community_sharing: false,
      retention_months: 12,
    });
    const call = lastCall();
    expect(call.init.method).toBe("PUT");
    expect(headersOf(call.init)["X-CSRF-Token"]).toBeUndefined();
    expect(getCsrfToken()).toBeNull();
  });

  it("maps the backend error envelope to ApiError with field errors", async () => {
    fetchMock.mockResolvedValueOnce(
      errorResponse(422, "validation.failed", "The request could not be processed.", [
        { field: "display_name", issue: "Display name is required." },
        { field: "display_name", issue: "Second issue is ignored by fieldErrors()." },
        { field: null, issue: "General issue" },
      ]),
    );

    const error = await api.profile.update({ display_name: "" }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    const apiError = error as ApiError;
    expect(apiError.status).toBe(422);
    expect(apiError.code).toBe("validation.failed");
    expect(apiError.message).toBe("The request could not be processed.");
    expect(apiError.requestId).toBe("req-123");
    expect(apiError.fieldErrors()).toEqual({
      display_name: "Display name is required.",
    });
    expect(apiError.details).toHaveLength(3);
  });

  it("maps network failures to a friendly network.error ApiError", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const error = await api.auth.me().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(0);
    expect((error as ApiError).code).toBe("network.error");
    expect((error as ApiError).message).toMatch(/could not reach/i);
  });

  it("rejects primitive JSON success payloads instead of trusting a TypeScript cast", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse("unexpected"));
    const error = await api.auth.me().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("malformed.response");
  });

  it("passes a bounded timeout signal to fetch", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await api.auth.me();
    expect(lastCall().init.signal).toBeInstanceOf(AbortSignal);
  });

  it("rethrows AbortError untouched so aborted requests stay silent", async () => {
    const abort = new Error("aborted");
    abort.name = "AbortError";
    fetchMock.mockRejectedValueOnce(abort);
    const error = await api.dashboard.summary().catch((e: unknown) => e);
    expect(error).toBe(abort);
    expect(error).not.toBeInstanceOf(ApiError);
  });

  it("returns undefined for 204 responses (logout)", async () => {
    setCsrfToken("csrf-token-2");
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(api.auth.logout()).resolves.toBeUndefined();
    const call = lastCall();
    expect(call.init.method).toBe("POST");
    expect(headersOf(call.init)["X-CSRF-Token"]).toBe("csrf-token-2");
  });

  it("builds activity, search and scan URLs with query parameters", async () => {
    fetchMock.mockResolvedValue(jsonResponse({ items: [], next_cursor: null }));
    await api.activity.list({ limit: 5, cursor: "abc" });
    expect(lastCall().url).toBe("http://localhost:8000/api/v1/activity?limit=5&cursor=abc");

    fetchMock.mockResolvedValue(jsonResponse({ query: "otp", lessons: [], scans: [], alerts: [], total: 0 }));
    await api.search.query("otp", "scans");
    expect(lastCall().url).toBe("http://localhost:8000/api/v1/search?q=otp&type=scans");

    fetchMock.mockResolvedValue(jsonResponse({ query: "otp", lessons: [], scans: [], alerts: [], total: 0 }));
    await api.search.query("otp");
    expect(lastCall().url).toBe("http://localhost:8000/api/v1/search?q=otp");

    fetchMock.mockResolvedValue(jsonResponse({}));
    await api.scans.get(6);
    expect(lastCall().url).toBe("http://localhost:8000/api/v1/scans/6");
  });

  it("downloads the privacy export as a Blob", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response('{"user":{}}', {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const blob = await api.privacy.exportData();
    expect(blob).toBeInstanceOf(Blob);
    expect(await blob.text()).toBe('{"user":{}}');
    const call = lastCall();
    expect(call.url).toBe("http://localhost:8000/api/v1/privacy/export");
    expect(call.init.method).toBe("GET");
  });

  it("deletes the account with an explicit confirm body", async () => {
    setCsrfToken("csrf-token-3");
    fetchMock.mockResolvedValueOnce(
      jsonResponse(
        { deleted_scans: 6, deleted_reports: 1, revoked_sessions: 2, account_deleted: true },
        200,
      ),
    );
    const result = await api.privacy.remove();
    expect(result).toEqual({
      deleted_scans: 6,
      deleted_reports: 1,
      revoked_sessions: 2,
      account_deleted: true,
    });
    const call = lastCall();
    expect(call.init.method).toBe("POST");
    expect(call.url).toBe("http://localhost:8000/api/v1/privacy/delete");
    expect(JSON.parse(String(call.init.body))).toEqual({ confirm: true });
    expect(headersOf(call.init)["X-CSRF-Token"]).toBe("csrf-token-3");
  });
});

function generateCsrfHeaderPresence(init: RequestInit): boolean {
  return Object.keys(headersOf(init)).some((key) => key.toLowerCase() === "x-csrf-token");
}
