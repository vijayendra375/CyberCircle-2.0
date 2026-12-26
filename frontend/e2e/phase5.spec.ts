import { expect, test, type BrowserContext, type Page } from "@playwright/test";

/**
 * Phase 5 browser journeys against the REAL Phase 5 backend (features
 * 33-37, 39). All data is synthetic (seeded demo rows + reports created by
 * this suite, each tagged with a unique run token and cleaned up by the
 * owner-deletion step). Sessions come from the setup projects' storageState
 * (student + moderator) to stay below the auth rate limit.
 *
 * Assertions wait on specific conditions (no arbitrary sleeps) and verify
 * honest behaviour: approved-only public alerts, server-confirmed success,
 * duplicate conflicts, role enforcement, and truthful threat-source states.
 */

const apiBase = process.env.E2E_API_URL ?? "http://localhost:8000/api/v1";

async function alertTotal(context: BrowserContext, category: string): Promise<number> {
  const response = await context.request.get(
    `${apiBase}/community/alerts?category=${category}`,
  );
  const responseBody = await response.text();
  expect(response.ok(), `GET community alerts failed: HTTP ${response.status()} — ${responseBody.slice(0, 500)}`).toBeTruthy();
  const body = JSON.parse(responseBody) as { total: number };
  return body.total;
}

async function openCommunity(page: Page) {
  await page.goto("/community");
  await expect(
    page.getByRole("heading", { name: "Community Threat Radar", level: 1 }),
  ).toBeVisible();
}

/**
 * Community report submission requires the per-user privacy switch
 * (`community_sharing`, default off, enforced by the backend with 403).
 * Enable it through the real Privacy Centre UI when it is not already on.
 */
async function ensureCommunitySharingEnabled(page: Page) {
  await page.goto("/privacy");
  const sharing = page.getByRole("checkbox", { name: /Community sharing/ });
  await expect(sharing).toBeVisible();
  if (!(await sharing.isChecked())) {
    await sharing.check();
    await page.getByRole("button", { name: "Save privacy settings" }).click();
    await expect(page.getByText("Privacy settings saved.")).toBeVisible();
  }
}

/** Owner-deletes every report owned by the student session (test cleanup). */
async function cleanupOwnReports(context: BrowserContext) {
  const me = await context.request.get(`${apiBase}/auth/me`);
  if (!me.ok()) return;
  const { csrf_token: csrf } = (await me.json()) as { csrf_token: string };
  const mine = await context.request.get(`${apiBase}/community/reports/mine`);
  if (!mine.ok()) return;
  const { reports } = (await mine.json()) as { reports: Array<{ id: number }> };
  for (const report of reports) {
    await context.request.delete(`${apiBase}/community/reports/${report.id}`, {
      headers: { "X-CSRF-Token": csrf },
      data: { confirm: true },
    });
  }
}

test.describe("Phase 5 community & threat modules (real backend)", () => {
  test("community page loads real verified alerts; validation is local", async ({
    page,
  }) => {
    await openCommunity(page);

    // The backend is connected: no "not connected" banner.
    await expect(
      page.getByText(/The Community backend API is not connected/),
    ).toHaveCount(0);

    // Seeded approved alerts appear, labelled as moderator-verified.
    await expect(page.getByText("Verified by moderator").first()).toBeVisible();

    // Local validation runs before any request.
    await page.getByRole("button", { name: "Submit report" }).click();
    await expect(page.getByText("Choose a category.")).toBeVisible();
    await expect(
      page.getByText("Please write at least 20 characters."),
    ).toBeVisible();

    // Privacy notice present.
    await expect(page.getByText("What we collect")).toBeVisible();
  });

  test("report lifecycle: submit → duplicate → pending → approve → alert → delete", async ({
    browser,
  }) => {
    test.setTimeout(120_000);

    const studentContext = await browser.newContext({
      storageState: "e2e/.auth/student.json",
      // Manual contexts do not inherit `use.reducedMotion`; disable smooth
      // scrolling so click actionability checks are deterministic.
      reducedMotion: "reduce",
    });
    const moderatorContext = await browser.newContext({
      storageState: "e2e/.auth/moderator.json",
      reducedMotion: "reduce",
    });
    const studentPage = await studentContext.newPage();
    const moderatorPage = await moderatorContext.newPage();

    // Letters only: the redaction pipeline masks digit runs (e.g. account
    // numbers), and we want the marker to survive redaction for the
    // moderator review step.
    const marker = Array.from({ length: 10 }, () =>
      String.fromCharCode(97 + Math.floor(Math.random() * 26)),
    ).join("");
    const token = `synthetic-lifecycle-${marker}`;
    const description = `${token}: a message pretended to be my school and asked for my OTP and a small fee. Synthetic test report.`;

    try {
      // 0. Enable community sharing in the Privacy Centre (default off).
      await ensureCommunitySharingEnabled(studentPage);

      // 1. Student submits a synthetic report (UI).
      await openCommunity(studentPage);
      await studentPage
        .getByLabel(/What kind of message was it\?/)
        .selectOption("impersonation");
      await studentPage.getByLabel(/What happened\?/).fill(description);
      await studentPage.getByRole("button", { name: "Submit report" }).click();
      await expect(
        studentPage.getByText(/Report submitted\. It is now pending moderator review/),
      ).toBeVisible();

      // 2. Duplicate submission is rejected honestly (409 conflict).
      // (The form resets after a successful submission, so re-fill it.)
      await studentPage
        .getByLabel(/What kind of message was it\?/)
        .selectOption("impersonation");
      await studentPage.getByLabel(/What happened\?/).fill(description);
      await studentPage.getByRole("button", { name: "Submit report" }).click();
      await expect(
        studentPage.getByText(/A very similar report was already submitted/),
      ).toBeVisible();

      // 3. My Reports shows the pending submission with a status chip.
      await expect(
        studentPage.locator("section", { hasText: "Your reports" }).getByText("Pending review").first(),
      ).toBeVisible();

      // 4. Baseline public alert count for the category.
      const before = await alertTotal(studentContext, "impersonation");

      // 5. Moderator approves through the moderation UI (confirm modal).
      await moderatorPage.goto("/moderation");
      await expect(
        moderatorPage.getByRole("heading", { name: "Moderation workspace", level: 1 }),
      ).toBeVisible();
      // The queue is oldest-first (fairness); our new report is the LAST
      // pending item (page size 20 covers the seeded + new items).
      const pendingItems = moderatorPage.locator("li", {
        hasText: "Pending review",
      });
      const queueItem = pendingItems.last();
      await queueItem.getByRole("button", { name: "Review" }).click();
      // Redacted content is shown for review (the token survives redaction).
      await expect(queueItem).toContainText(token);
      await queueItem.getByRole("button", { name: /Approve and publish/ }).click();
      await moderatorPage.getByRole("button", { name: "Confirm" }).click();
      await expect(
        moderatorPage.getByText(/Approved — a verified alert was published\./),
      ).toBeVisible();

      // 6. The approved report is now a PUBLIC verified alert (server truth).
      const after = await alertTotal(studentContext, "impersonation");
      expect(after).toBe(before + 1);

      // 7. The student sees that exact report in the public feed
      //    (verified labelling on the approved alert).
      await openCommunity(studentPage);
      await studentPage.locator("#alert-category").selectOption("impersonation");
      // Scope to the public alerts region ("Your reports" also shows a
      // cluster label derived from the report content).
      const lifecycleAlert = studentPage
        .getByRole("region", { name: "Verified community alerts" })
        .locator("li", { hasText: token });
      await expect(lifecycleAlert).toBeVisible();
      await expect(lifecycleAlert).toContainText("Verified by moderator");

      // 8. Owner deletes the report through the confirmation modal.
      await openCommunity(studentPage);
      const mineSection = studentPage.locator("section", {
        hasText: "Your reports",
      });
      await mineSection.getByRole("button", { name: "Delete" }).first().click();
      await expect(
        studentPage.getByRole("heading", { name: "Delete this report?" }),
      ).toBeVisible();
      await studentPage.getByRole("button", { name: /Yes, delete/ }).click();
      await expect(studentPage.getByText("Report deleted.")).toBeVisible();

      // 9. The public alert disappeared with the deleted report.
      const final = await alertTotal(studentContext, "impersonation");
      expect(final).toBe(before);
    } finally {
      // Clean up any report created by this test (including reports left
      // behind by an earlier failed run) so the demo DB stays repeatable.
      // Owner-only deletion goes through the real API with the session's
      // CSRF token; seeded reports have no owner and are never touched.
      try {
        await cleanupOwnReports(studentContext);
      } catch {
        // Never mask the original test result with a cleanup error.
      }
      await studentContext.close();
      await moderatorContext.close();
    }
  });

  test("moderation access is role-enforced and privacy-safe", async ({
    browser,
  }) => {
    // Student: denied, and no moderation data is exposed.
    const studentContext = await browser.newContext({
      storageState: "e2e/.auth/student.json",
      // Manual contexts do not inherit `use.reducedMotion`; disable smooth
      // scrolling so click actionability checks are deterministic.
      reducedMotion: "reduce",
    });
    const studentPage = await studentContext.newPage();
    await studentPage.goto("/moderation");
    await expect(
      studentPage.getByRole("heading", { name: /Moderator access only/ }),
    ).toBeVisible();
    await expect(
      studentPage.getByRole("heading", { name: "Moderation workspace" }),
    ).toHaveCount(0);
    await studentContext.close();

    // Moderator: queue loads with redacted content only; no submitter email.
    const moderatorContext = await browser.newContext({
      storageState: "e2e/.auth/moderator.json",
      reducedMotion: "reduce",
    });
    const moderatorPage = await moderatorContext.newPage();
    await moderatorPage.goto("/moderation");
    await expect(
      moderatorPage.getByRole("heading", { name: "Moderation workspace", level: 1 }),
    ).toBeVisible();
    // Seeded pending reports exist in the demo database.
    await expect(moderatorPage.getByText("Pending review").first()).toBeVisible();
    const firstItem = moderatorPage.locator("li", { hasText: "Pending review" }).first();
    await firstItem.getByRole("button", { name: "Review" }).click();
    await expect(
      moderatorPage.getByText("Only redacted content is shown.").first(),
    ).toBeVisible();
    // Privacy: no submitter identity material on a moderator page.
    await expect(
      moderatorPage.getByText("student@demo.cybercircle.example"),
    ).toHaveCount(0);
    await moderatorContext.close();
  });

  test("threat monitor shows honest source states", async ({ browser }) => {
    // Student: status + items (or honest empty state); no refresh control.
    const studentContext = await browser.newContext({
      storageState: "e2e/.auth/student.json",
      // Manual contexts do not inherit `use.reducedMotion`; disable smooth
      // scrolling so click actionability checks are deterministic.
      reducedMotion: "reduce",
    });
    const studentPage = await studentContext.newPage();
    await studentPage.goto("/threats");
    await expect(
      studentPage.getByRole("heading", { name: "Threat intelligence monitor", level: 1 }),
    ).toBeVisible();
    await expect(
      studentPage.getByText(/published reports about threats in the wild/).first(),
    ).toBeVisible();
    // One of the four honest source states is always displayed.
    await expect(
      studentPage
        .getByText(/^(Live|Cached|Synthetic demonstration|Unavailable)$/)
        .first(),
    ).toBeVisible();
    // With no feed configured, seeded sample items (or the empty state) show.
    await expect(
      studentPage
        .getByText("Synthetic demonstration")
        .first()
        .or(studentPage.getByText(/No threat intelligence items to show/).first()),
    ).toBeVisible();
    // Students never see the admin refresh control.
    await expect(
      studentPage.getByRole("button", { name: "Refresh now" }),
    ).toHaveCount(0);
    await studentContext.close();

    // Moderator: refresh exists and reports the honest no_provider outcome
    // (no feed is configured) — never a fake success.
    const moderatorContext = await browser.newContext({
      storageState: "e2e/.auth/moderator.json",
      reducedMotion: "reduce",
    });
    const moderatorPage = await moderatorContext.newPage();
    await moderatorPage.goto("/threats");
    const refreshButton = moderatorPage.getByRole("button", {
      name: "Refresh now",
    });
    await expect(refreshButton).toBeVisible();
    await refreshButton.click();
    await expect(
      moderatorPage.getByText(/No feed provider is configured/),
    ).toBeVisible();
    await expect(moderatorPage.getByText("Refresh completed.")).toHaveCount(0);
    await moderatorContext.close();
  });
});