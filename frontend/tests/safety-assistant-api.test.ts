import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  isAssistantStatus,
  safetyAssistantApi,
} from "@/lib/safety-assistant-api";
import { ApiError, setCsrfToken } from "@/lib/api";

const fetchMock = vi.fn();

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function lastCall(): { url: string; init: RequestInit } {
  const call = fetchMock.mock.calls.at(-1);
  if (!call) throw new Error("fetch was not called");
  return { url: String(call[0]), init: (call[1] ?? {}) as RequestInit };
}

const okResult = {
  answer: "Never share your OTP with anyone.",
  topic: "account_security",
  status: "ok",
  message: "Here is some guidance based on your question.",
};

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  setCsrfToken(null);
});

afterEach(() => {
  vi.unstubAllGlobals();
  setCsrfToken(null);
});

describe("safety assistant API client (feature 40 contract)", () => {
  it("posts the question to /safety-assistant/ask with session credentials", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(okResult));
    const result = await safetyAssistantApi.ask({
      question: "Someone asked for my OTP. What do I do?",
      topic: "account_security",
    });

    const { url, init } = lastCall();
    expect(url).toBe("http://localhost:8000/api/v1/safety-assistant/ask");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(JSON.parse(String(init.body))).toEqual({
      question: "Someone asked for my OTP. What do I do?",
      topic: "account_security",
    });
    expect(result.status).toBe("ok");
  });

  it("sends the CSRF token on the unsafe request", async () => {
    setCsrfToken("csrf-assistant-1");
    fetchMock.mockResolvedValueOnce(jsonResponse(okResult));
    await safetyAssistantApi.ask({ question: "Why is privacy important?" });

    const { init } = lastCall();
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe(
      "csrf-assistant-1",
    );
  });

  it("defaults a missing topic to null (server schema allows null only)", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(okResult));
    await safetyAssistantApi.ask({ question: "General question here." });

    const { init } = lastCall();
    expect(JSON.parse(String(init.body))).toEqual({
      question: "General question here.",
      topic: null,
    });
  });

  it("surfaces the API error envelope (e.g. 422 validation)", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(
        {
          error: {
            code: "validation.failed",
            message: "The request could not be processed.",
            details: [{ field: "question", issue: "String should have at least 1 character." }],
            request_id: "req-40",
          },
        },
        422,
      ),
    );
    try {
      await safetyAssistantApi.ask({ question: "" });
      expect.unreachable("should have thrown");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      const apiError = error as ApiError;
      expect(apiError.status).toBe(422);
      expect(apiError.code).toBe("validation.failed");
      expect(apiError.fieldErrors().question).toContain("at least 1 character");
    }
  });

  it("surfaces rate-limit (429) responses honestly", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(
        {
          error: { code: "rate_limited", message: "Too many requests.", details: [], request_id: null },
        },
        429,
      ),
    );
    await expect(safetyAssistantApi.ask({ question: "x" })).rejects.toMatchObject({
      status: 429,
      code: "rate_limited",
    });
  });

  it("surfaces unauthenticated (401) responses honestly", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(
        {
          error: { code: "auth.required", message: "Sign in to continue.", details: [], request_id: null },
        },
        401,
      ),
    );
    await expect(safetyAssistantApi.ask({ question: "x" })).rejects.toMatchObject({
      status: 401,
    });
  });

  it("sanitizes a malformed 2xx body into an ApiError (never a fake success)", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response("<html>not json</html>", {
        status: 200,
        headers: { "Content-Type": "text/html" },
      }),
    );
    try {
      await safetyAssistantApi.ask({ question: "x" });
      expect.unreachable("should have thrown");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      expect((error as ApiError).code).toBe("malformed.response");
    }
  });

  it("reports network failures without leaking internals", async () => {
    fetchMock.mockRejectedValueOnce(new Error("boom"));
    await expect(safetyAssistantApi.ask({ question: "x" })).rejects.toBeInstanceOf(ApiError);
  });

  it("forwards the abort signal", async () => {
    const controller = new AbortController();
    fetchMock.mockImplementation((_url: unknown, init: RequestInit) =>
      new Promise((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => {
          const abortError = new Error("aborted");
          abortError.name = "AbortError";
          reject(abortError);
        });
      }),
    );
    const promise = safetyAssistantApi.ask({ question: "slow" }, controller.signal);
    controller.abort();
    await expect(promise).rejects.toMatchObject({ name: "AbortError" });
  });

  it("only accepts the three honest backend statuses", () => {
    expect(isAssistantStatus("ok")).toBe(true);
    expect(isAssistantStatus("unavailable")).toBe(true);
    expect(isAssistantStatus("error")).toBe(true);
    expect(isAssistantStatus("success")).toBe(false);
    expect(isAssistantStatus("")).toBe(false);
  });
});