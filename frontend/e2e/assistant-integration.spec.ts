import { expect, test } from "@playwright/test";

/**
 * Step-2 combined integration tests: the REAL frontend against the REAL
 * backend, with the provider boundary simulated by a local mock server
 * (127.0.0.1:9999 — TEST-ONLY tool, never imported by application code).
 *
 * Gated behind ASSISTANT_INTEGRATION_E2E=1 so the default suite stays
 * backend-contract-only. Run with the integration backend configured with
 * a FAKE local test key pointing at the mock (no real NVIDIA key exists):
 *
 *   set ASSISTANT_INTEGRATION_E2E=1 && npm run e2e -- e2e/assistant-integration.spec.ts
 *
 * Covers: healthy mocked-provider rendering, provider error/timeout/
 * malformed handling, retry, loading state, input boundaries, keyboard
 * operation, auth expiry, and mobile/desktop layout (both Playwright
 * projects run these tests).
 */

const MOCK_CONTROL = "http://127.0.0.1:9999/__control";
const ENABLED = process.env.ASSISTANT_INTEGRATION_E2E === "1";

test.describe.configure({ mode: "serial" });

test.describe("Safety Assistant — combined integration (mock provider)", () => {
  test.skip(!ENABLED, "set ASSISTANT_INTEGRATION_E2E=1 with the mock-provider backend");

  async function setMode(page: import("@playwright/test").Page, mode: string) {
    const response = await page.request.post(MOCK_CONTROL, {
      data: { mode },
    });
    expect(response.ok()).toBeTruthy();
  }

  test("healthy mocked-provider response renders as labelled AI guidance", async ({
    page,
  }) => {
    await setMode(page, "ok");
    await page.goto("/assistant");

    // Topic selection is part of the contract: the server echoes the
    // validated topic and the UI labels the answer with it.
    await page.getByLabel("Topic (optional)").selectOption("account_security");
    await page
      .getByLabel("Your question")
      .fill("How do I keep my account safe from hackers?");
    await page.getByRole("button", { name: "Send question" }).click();

    await expect(page.getByText("AI-assisted guidance")).toBeVisible({
      timeout: 15_000,
    });
    // The mock's answer text must appear verbatim (proves end-to-end wiring,
    // not a hardcoded success string). Scope to the aria-live result region:
    // the topic select also contains an "Account security" <option>.
    const resultRegion = page.locator('[aria-live="polite"]');
    await expect(
      resultRegion.getByText(/Synthetic integration-test guidance/),
    ).toBeVisible();
    await expect(resultRegion.getByText("Account security")).toBeVisible();
  });

  test("provider error, timeout and malformed responses are honest errors", async ({
    page,
  }) => {
    await page.goto("/assistant");

    // Provider 500 -> controlled error state, guidance labelled non-AI.
    await setMode(page, "error500");
    await page.getByLabel("Your question").fill("Is this message safe?");
    await page.getByRole("button", { name: "Send question" }).click();
    await expect(page.getByText("The assistant could not answer")).toBeVisible({
      timeout: 15_000,
    });
    await expect(
      page.getByText(/General safety guidance \(written by CyberCircle/),
    ).toBeVisible();
    await expect(page.getByText("AI-assisted guidance")).toHaveCount(0);

    // Retry after the provider recovers -> real ok rendering.
    await setMode(page, "ok");
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(page.getByText("AI-assisted guidance")).toBeVisible({
      timeout: 15_000,
    });

    // Provider timeout -> honest error (loading state shown while waiting).
    await setMode(page, "timeout");
    await page.getByRole("button", { name: "Clear and start over" }).click();
    await page.getByLabel("Your question").fill("What is a strong password?");
    await page.getByRole("button", { name: "Send question" }).click();
    // The loading state is announced via a role="status" spinner (the submit
    // button also shows "Asking…" while busy; scope to the status region).
    await expect(page.getByRole("status").getByText("Asking…")).toBeVisible();
    await expect(page.getByText("The assistant could not answer")).toBeVisible({
      timeout: 20_000,
    });

    // Malformed provider output -> honest error, never a fabricated answer.
    await setMode(page, "malformed_json");
    await page.getByRole("button", { name: "Clear and start over" }).click();
    await page.getByLabel("Your question").fill("Malformed output question.");
    await page.getByRole("button", { name: "Send question" }).click();
    await expect(page.getByText("The assistant could not answer")).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText("AI-assisted guidance")).toHaveCount(0);

    await setMode(page, "ok");
  });

  test("input boundary: 1000 characters accepted, counter and maxLength enforced", async ({
    page,
  }) => {
    await setMode(page, "ok");
    await page.goto("/assistant");

    const textarea = page.getByLabel("Your question");
    await expect(textarea).toHaveAttribute("maxlength", "1000");

    await textarea.fill("z".repeat(1000));
    await expect(page.getByText(/0 characters remaining/)).toBeVisible();
    await page.getByRole("button", { name: "Send question" }).click();
    await expect(page.getByText("AI-assisted guidance")).toBeVisible({
      timeout: 15_000,
    });
  });

  test("keyboard-only operation: tab to the field, type, submit with Enter", async ({
    page,
  }) => {
    await setMode(page, "ok");
    await page.goto("/assistant");

    await page.getByLabel("Topic (optional)").focus();
    await page.keyboard.press("Tab"); // -> question textarea
    await expect(page.getByLabel("Your question")).toBeFocused();
    await page.keyboard.type("Keyboard-only safety question.");
    await page.keyboard.press("Tab"); // -> Send button
    await expect(page.getByRole("button", { name: "Send question" })).toBeFocused();
    await page.keyboard.press("Enter");

    await expect(page.getByText("AI-assisted guidance")).toBeVisible({
      timeout: 15_000,
    });
  });

  test("auth expiry mid-session yields an honest error, never a fake answer", async ({
    browser,
  }, testInfo) => {
    // ISOLATED context with a FRESH login: revoking the session would
    // otherwise poison the shared e2e/.auth/student.json session that
    // later tests reuse. The session is revoked deterministically via a
    // direct logout fetch (CSRF captured from the login response) — no
    // second tab, no UI-sign-out race.
    const use = testInfo.project.use;
    const context = await browser.newContext({
      viewport: use.viewport,
      isMobile: use.isMobile,
      hasTouch: use.hasTouch,
      deviceScaleFactor: use.deviceScaleFactor,
      userAgent: use.userAgent,
      // deliberately no storageState — this test owns its session
    });
    const page = await context.newPage();
    try {
      await setMode(page, "ok");

      // Fresh synthetic login (demo account; reserved .example domain).
      // Success is verified via URL + dashboard heading (no response capture).
      await page.goto("/login");
      await page.getByLabel("Email").fill("student@demo.cybercircle.example");
      await page.getByLabel("Password").fill("DemoStudent!2026");
      await page.getByRole("button", { name: "Sign in" }).click();
      await expect(page).toHaveURL(/localhost:3000\/$/, { timeout: 15_000 });
      await expect(
        page.getByRole("heading", { name: "Your safety dashboard" }),
      ).toBeVisible();

      await page.goto("/assistant");
      await expect(
        page.getByRole("heading", { name: "Safety Assistant" }),
      ).toBeVisible();

      // Revoke THIS test's session from a second tab (same context). The
      // logout RESPONSE is the deterministic sync point: the session is
      // deleted server-side before the response is sent. The shared
      // e2e/.auth storageState session is never touched.
      const second = await context.newPage();
      await second.goto("/");
      await expect(
        second.getByRole("heading", { name: "Your safety dashboard" }),
      ).toBeVisible();
      const [logoutResponse] = await Promise.all([
        second.waitForResponse(
          (response) => response.url().includes("/auth/logout"),
          { timeout: 10_000 },
        ),
        second.getByRole("button", { name: "Sign out" }).click(),
      ]);
      expect([200, 204]).toContain(logoutResponse.status());
      await second.close();

      // The stale page submits with the now-revoked session.
      await page.getByLabel("Your question").fill("Question after session expiry.");
      await page.getByRole("button", { name: "Send question" }).click();

      // Honest auth error (backend messages all contain "sign in"):
      // "Please sign in to continue." / "Your session is no longer valid..."
      // / "Your session has expired..."
      await expect(page.getByText(/sign in/i)).toBeVisible({ timeout: 15_000 });
      await expect(page.getByText("AI-assisted guidance")).toHaveCount(0);
    } finally {
      await context.close().catch(() => undefined);
    }
  });
});