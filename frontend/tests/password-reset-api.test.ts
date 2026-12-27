import { afterEach, describe, expect, it, vi } from "vitest";

import { completePasswordReset, requestPasswordReset } from "@/lib/password-reset-api";

describe("password recovery API", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("requests a reset with a generic endpoint and no token in the URL", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ message: "If an eligible account exists." }), { status: 202 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    await requestPasswordReset("student@example.org");
    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/auth/password-reset/request");
    expect(url).not.toContain("student@example.org");
    expect(options.credentials).toBe("include");
    expect(options.cache).toBe("no-store");
    expect(options.referrerPolicy).toBe("no-referrer");
    expect(options.signal).toBeInstanceOf(AbortSignal);
    expect(options.body).toBe(JSON.stringify({ email: "student@example.org" }));
  });

  it("posts the token only in the request body", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ message: "Password updated." }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    await completePasswordReset("opaque-one-time-token", "long unique passphrase");
    const [url, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/auth/password-reset/complete");
    expect(url).not.toContain("opaque-one-time-token");
    expect(options.body).toBe(JSON.stringify({ token: "opaque-one-time-token", password: "long unique passphrase" }));
    expect(options.referrerPolicy).toBe("no-referrer");
  });

  it("does not surface account-existence detail on reset-request errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 500 })));
    await expect(requestPasswordReset("student@example.org")).rejects.toThrow(
      "Unable to complete this request. Please try again.",
    );
  });
});
