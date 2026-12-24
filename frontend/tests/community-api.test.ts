import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, setCsrfToken } from "@/lib/api";
import {
  categoryLabel,
  communityApi,
  isBackendNotConnected,
  isDecisionConflictError,
  isDuplicateReportError,
  isModerationRole,
  type AlertPage,
  type ModerationDecisionResult,
  type ReportSubmissionResult,
  type ThreatItemPage,
  type ThreatStatus,
} from "@/lib/community-api";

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

function errorResponse(status: number, code: string, message: string): Response {
  return jsonResponse({ error: { code, message, details: [], request_id: "r1" } }, status);
}

function lastCall(): { url: string; init: RequestInit } {
  const call = fetchMock.mock.calls.at(-1);
  if (!call) throw new Error("fetch was not called");
  return { url: String(call[0]), init: (call[1] ?? {}) as RequestInit };
}

describe("community API client", () => {
  it("submits a report with CSRF on the unsafe method", async () => {
    setCsrfToken("csrf-1");
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ report_id: 9, status: "pending" } satisfies ReportSubmissionResult),
    );
    const result = await communityApi.submitReport({
      category: "impersonation",
      description: "A message pretending to be my school asked for my OTP.",
    });
    const { url, init } = lastCall();
    expect(url).toContain("/community/reports");
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-1");
    expect(result.status).toBe("pending");
  });

  it("surfaces duplicate submissions with the API error code", async () => {
    fetchMock.mockResolvedValueOnce(
      errorResponse(409, "duplicate.content", "A similar report already exists."),
    );
    await expect(
      communityApi.submitReport({ category: "other", description: "duplicate body text here" }),
    ).rejects.toMatchObject({ status: 409, code: "duplicate.content" });
  });

  it("flags a missing route (404) as backend-not-connected", async () => {
    fetchMock.mockResolvedValueOnce(errorResponse(404, "not_found", "Not found."));
    await expect(communityApi.alerts()).rejects.toBeInstanceOf(ApiError);
    expect(isBackendNotConnected(new ApiError(404, { code: "x", message: "x", details: [], request_id: null }))).toBe(true);
    expect(isBackendNotConnected(new ApiError(0, { code: "network.error", message: "x", details: [], request_id: null }))).toBe(true);
    expect(isBackendNotConnected(new ApiError(403, { code: "x", message: "x", details: [], request_id: null }))).toBe(false);
  });

  it("loads verified alerts with safe filter params", async () => {
    const page: AlertPage = {
      items: [
        {
          id: 1,
          title: "OTP phishing",
          summary: "Synthetic demo alert.",
          severity: "high",
          category: "impersonation",
          cluster_size: 3,
          published_at: "2026-12-01T10:00:00Z",
          expires_at: null,
          stale: false,
        },
      ],
      total: 1,
      page: 1,
    };
    fetchMock.mockResolvedValueOnce(jsonResponse(page));
    const result = await communityApi.alerts({ page: 1, category: "impersonation", q: "otp" });
    const { url } = lastCall();
    expect(url).toContain("/community/alerts?");
    expect(url).toContain("category=impersonation");
    expect(url).toContain("q=otp");
    expect(result.items[0]?.stale).toBe(false);
  });

  it("loads the moderation queue and records decisions", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        items: [
          {
            id: 4,
            alias: "quiet-owl",
            category: "payment_pressure",
            content_redacted: "Asked me to pay [REDACTED] fee.",
            submitted_at: "2026-12-10T09:00:00Z",
            cluster_label: "Fake fee requests",
            cluster_size: 2,
          },
        ],
        total: 1,
        page: 1,
      }),
    );
    const queue = await communityApi.moderationQueue({ page: 1, status: "pending" });
    expect(lastCall().url).toContain("/community/moderation/queue?");
    expect(queue.items[0]?.content_redacted).toContain("[REDACTED]");

    setCsrfToken("csrf-2");
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ id: 4, status: "approved", alert_id: 7 } satisfies ModerationDecisionResult),
    );
    const decision = await communityApi.moderate(4, "approve", "Looks synthetic but verified.");
    const { url, init } = lastCall();
    expect(url).toContain("/community/moderation/4/decision");
    expect(init.method).toBe("POST");
    expect(decision.status).toBe("approved");
  });

  it("rejects moderation with a 403 from the server (role enforcement)", async () => {
    fetchMock.mockResolvedValueOnce(errorResponse(403, "forbidden", "Moderators only."));
    await expect(communityApi.moderate(1, "reject")).rejects.toMatchObject({ status: 403 });
  });

  it("loads threat items and true source status", async () => {
    const items: ThreatItemPage = {
      items: [
        {
          id: 2,
          source: "sample",
          source_id: "sample-2",
          title: "Sample advisory",
          category: "phishing",
          summary: "Clearly-labelled demonstration item.",
          advisory_url: null,
          published_at: "2026-12-05T08:00:00Z",
          fetched_at: "2026-12-10T08:00:00Z",
          freshness: "stale",
          confidence: 0.4,
          limitations: "Sample data; not a live feed.",
          educational_note: "Treat similar real advisories calmly.",
          state: "sample",
        },
      ],
      total: 1,
      page: 1,
    };
    fetchMock.mockResolvedValueOnce(jsonResponse(items));
    const result = await communityApi.threatItems({ freshness: "stale" });
    expect(lastCall().url).toContain("freshness=stale");
    expect(result.items[0]?.state).toBe("sample");

    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        provider_configured: false,
        mode: "unavailable",
        last_refreshed_at: null,
        ttl_minutes: null,
        items_count: 0,
      } satisfies ThreatStatus),
    );
    const status = await communityApi.threatStatus();
    expect(status.mode).toBe("unavailable");
    expect(status.provider_configured).toBe(false);
  });

  it("requests an admin refresh with CSRF", async () => {
    setCsrfToken("csrf-3");
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ status: "ok", items_count: 3, refreshed_at: "2026-12-19T21:00:00Z" }),
    );
    await communityApi.refreshThreats();
    const { url, init } = lastCall();
    expect(url).toContain("/threats/refresh");
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-3");
  });
});

describe("community API client — Phase 5 backend integration", () => {
  it("deletes a report with confirm:true and CSRF (feature 35-A3)", async () => {
    setCsrfToken("csrf-del");
    fetchMock.mockResolvedValueOnce(jsonResponse({ deleted: true }));
    const result = await communityApi.deleteReport(42);
    const { url, init } = lastCall();
    expect(url).toContain("/community/reports/42");
    expect(init.method).toBe("DELETE");
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-del");
    expect(JSON.parse(String(init.body))).toEqual({ confirm: true });
    expect(result.deleted).toBe(true);
  });

  it("recognises the backend duplicate conflict (409 / code conflict)", async () => {
    // The backend raises ConflictError: HTTP 409 with code "conflict".
    const conflict = new ApiError(409, {
      code: "conflict",
      message:
        "This exact report has already been submitted. Moderators review every submission; duplicate reports are not accepted.",
      details: [],
      request_id: null,
    });
    expect(isDuplicateReportError(conflict)).toBe(true);
    expect(isDecisionConflictError(conflict)).toBe(true);

    fetchMock.mockResolvedValueOnce(
      errorResponse(409, "conflict", "This exact report has already been submitted."),
    );
    await expect(
      communityApi.submitReport({ category: "other", description: "same body text again here" }),
    ).rejects.toMatchObject({ status: 409 });

    // Non-conflict errors are not duplicates.
    expect(isDuplicateReportError(new ApiError(422, { code: "validation.failed", message: "x", details: [], request_id: null }))).toBe(false);
    expect(isDuplicateReportError(new Error("network"))).toBe(false);
  });

  it("never sends a search query shorter than two characters", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ items: [], total: 0, page: 1 }))
      .mockResolvedValueOnce(jsonResponse({ items: [], total: 0, page: 1 }));
    await communityApi.alerts({ q: "a" });
    expect(lastCall().url).not.toContain("q=");
    await communityApi.alerts({ q: "otp" });
    expect(lastCall().url).toContain("q=otp");
  });

  it("passes refresh outcome tokens through honestly", async () => {
    for (const status of ["ok", "no_provider", "throttled", "error"]) {
      fetchMock.mockResolvedValueOnce(
        jsonResponse({ status, items_count: 0, refreshed_at: null }),
      );
      const result = await communityApi.refreshThreats();
      expect(result.status).toBe(status);
    }
  });

  it("surfaces moderation decision conflicts (409)", async () => {
    setCsrfToken("csrf-mod");
    fetchMock.mockResolvedValueOnce(
      errorResponse(409, "conflict", "This report was already decided."),
    );
    await expect(communityApi.moderate(7, "approve")).rejects.toMatchObject({
      status: 409,
    });
  });

  it("exposes role and category helpers", () => {
    expect(isModerationRole("moderator")).toBe(true);
    expect(isModerationRole("admin")).toBe(true);
    expect(isModerationRole("student")).toBe(false);
    expect(isModerationRole("parent")).toBe(false);
    expect(isModerationRole(undefined)).toBe(false);
    expect(categoryLabel("impersonation")).toBe("Impersonation / fake identity");
    expect(categoryLabel("unknown_thing")).toBe("unknown thing");
  });
});