import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { academyApi } from "@/lib/academy-api";
import { ApiError, setCsrfToken } from "@/lib/api";

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  setCsrfToken(null);
});

afterEach(() => {
  vi.unstubAllGlobals();
  setCsrfToken(null);
});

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

describe("academy API client", () => {
  it("fetches lessons from the academy endpoint", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ lessons: [] }));
    await academyApi.lessons();
    expect(lastCall().url).toContain("/academy/lessons");
  });

  it("encodes the lesson slug in the path", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ slug: "x", content: "" }));
    await academyApi.lesson("odd slug/with stuff");
    expect(lastCall().url).toContain("/academy/lessons/odd%20slug%2Fwith%20stuff");
  });

  it("sends the CSRF token on progress writes", async () => {
    setCsrfToken("csrf-abc");
    fetchMock.mockResolvedValueOnce(jsonResponse({ slug: "s", status: "completed" }));
    await academyApi.markProgress("s", "completed");
    const { init } = lastCall();
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-abc");
    expect(JSON.parse(String(init.body))).toEqual({ status: "completed" });
  });

  it("builds quiz query parameters deterministically", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ questions: [] }));
    await academyApi.quiz({ topic: "impersonation", count: 3 });
    const url = lastCall().url;
    expect(url).toContain("topic=impersonation");
    expect(url).toContain("count=3");
  });

  it("posts the bounded scenario check payload", async () => {
    setCsrfToken("csrf-xyz");
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        slug: "s",
        kind: "suspicious",
        risk_level: "low",
        risk_score: 10,
        findings: [],
        caught: [],
        missed: [],
        wrong_flags: [],
        safe_next_steps: [],
        teaching_text: "",
      }),
    );
    await academyApi.checkScenario("otp-emergency-message", ["URGENT"], 1);
    const { init } = lastCall();
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({
      marked_phrases: ["URGENT"],
      decision_choice: 1,
    });
  });

  it("surfaces the API error envelope", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(
        { error: { code: "validation.failed", message: "Bad input.", details: [], request_id: "r1" } },
        422,
      ),
    );
    try {
      await academyApi.checkScenario("s", []);
      expect.unreachable("should have thrown");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      const apiError = error as ApiError;
      expect(apiError.status).toBe(422);
      expect(apiError.code).toBe("validation.failed");
      expect(apiError.message).toBe("Bad input.");
    }
  });

  it("reports network failures without leaking internals", async () => {
    fetchMock.mockRejectedValueOnce(new Error("boom"));
    await expect(academyApi.progress()).rejects.toBeInstanceOf(ApiError);
  });

  it("sanitizes a malformed 2xx JSON body into an ApiError", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response("<html>not json</html>", {
        status: 200,
        headers: { "Content-Type": "text/html" },
      }),
    );
    try {
      await academyApi.progress();
      expect.unreachable("should have thrown");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      const apiError = error as ApiError;
      expect(apiError.code).toBe("malformed.response");
      expect(apiError.message).toBe("The server returned an unexpected response. Please try again.");
    }
  });

  it("fetches the scan learning mapping", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        scan_id: 7,
        categories: ["urgency"],
        lessons: [],
        quiz_topics: ["suspicious_messages"],
        general: false,
      }),
    );
    const mapping = await academyApi.scanLearn(7);
    expect(lastCall().url).toContain("/scans/7/learn");
    expect(mapping.general).toBe(false);
  });
});