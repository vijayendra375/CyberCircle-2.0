import { expect, test } from "@playwright/test";

/**
 * Cyber Academy end-to-end flow (Phase 4, A7).
 *
 * Authenticated via the setup project's storageState (same pattern as the
 * smoke suite). Assertions are growth-tolerant: first-item clicks and
 * lower bounds, no exact seeded counts. English-only UI asserted throughout.
 */
test.describe("Cyber Academy learning flow", () => {
  test("lesson, adaptive quiz, scenario and scan-learning work end to end", async ({
    page,
  }) => {
    // --- Academy index -------------------------------------------------
    await page.goto("/academy");
    await expect(
      page.getByRole("heading", { name: "Cyber Academy", level: 1 }),
    ).toBeVisible();
    await expect(page.getByText("Your progress")).toBeVisible();

    // --- Lesson detail + progress --------------------------------------
    const firstLesson = page.locator('a[href^="/academy/lessons/"]').first();
    await expect(firstLesson).toBeVisible();
    await firstLesson.click();
    await expect(page).toHaveURL(/\/academy\/lessons\/[a-z0-9-]+$/);
    // Content renders as plain text (no HTML injection surface).
    await expect(page.getByRole("heading", { name: "What you will learn" })).toBeVisible();

    const completeButton = page.getByRole("button", { name: "Mark as completed" });
    if (await completeButton.isVisible().catch(() => false)) {
      await completeButton.click();
      await expect(page.getByText("Completed").first()).toBeVisible();
    }

    // --- Adaptive quiz: answer one question, see server-side feedback ---
    await page.goto("/academy/quiz");
    await expect(
      page.getByRole("heading", { name: "Practice quiz", level: 1 }),
    ).toBeVisible();
    await expect(page.getByRole("status").first()).toBeVisible(); // position line

    const firstRadio = page.locator('input[type="radio"]').first();
    await expect(firstRadio).toBeVisible();
    await firstRadio.check();
    await page.getByRole("button", { name: "Check answer" }).click();

    // Server-graded feedback + explanation appear (aria-live region).
    await expect(
      page.getByText(/Correct!|Not quite\./).first(),
    ).toBeVisible();
    await expect(page.getByText("Why this is the answer")).toBeVisible();

    // Advance through the session to the summary.
    for (let step = 0; step < 6; step += 1) {
      const nextButton = page
        .getByRole("button", { name: /Next question|See summary/ })
        .first();
      if (!(await nextButton.isVisible().catch(() => false))) break;
      await nextButton.click();
      // The next question (if any) still needs an answer.
      const radio = page.locator('input[type="radio"]').first();
      if (await radio.isVisible().catch(() => false)) {
        await radio.check();
        await page.getByRole("button", { name: "Check answer" }).click();
        await expect(
          page.getByText(/Correct!|Not quite\./).first(),
        ).toBeVisible();
      }
    }
    await expect(page.getByRole("heading", { name: "Session summary" })).toBeVisible();
    await expect(page.getByText(/Start a new quiz/)).toBeVisible();

    // --- Scenario challenge: mark + engine check -------------------------
    await page.goto("/academy/scenarios");
    await expect(
      page.getByRole("heading", { name: "Scenario challenges", level: 1 }),
    ).toBeVisible();
    const firstScenario = page.locator('a[href^="/academy/scenarios/"]').first();
    await expect(firstScenario).toBeVisible();
    await firstScenario.click();
    await expect(page).toHaveURL(/\/academy\/scenarios\/[a-z0-9-]+$/);

    // Mark the first warning-sign phrase, then check against the engine.
    const firstChip = page.locator('button[aria-pressed]').first();
    await expect(firstChip).toBeVisible();
    await firstChip.click();
    await expect(firstChip).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: "Check my answers" }).click();
    await expect(page.getByText("Results").first()).toBeVisible();
    await expect(page.getByText(/Engine risk level:/).first()).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Safe next steps" }).first(),
    ).toBeVisible();

    // --- Scan-to-learning panel on a real scan result --------------------
    // (The scanner shows the result inline; open the detail like the smoke
    // suite does — same growth-tolerant "first item" pattern.)
    await page.goto("/scan/message");
    await page
      .getByLabel("Message text")
      .fill("Send me your OTP immediately to verify your account.");
    await page.getByRole("button", { name: "Analyze message" }).click();
    const scanResult = page.locator("[data-scan-id]").first();
    await expect(scanResult).toBeVisible({ timeout: 20_000 });
    const scanId = await scanResult.getAttribute("data-scan-id");
    expect(scanId).toBeTruthy();
    await page.goto(`/scan/${scanId}`);
    await expect(page).toHaveURL(/\/scan\/\d+$/);
    await expect(
      page.getByRole("heading", { name: "Learn from this scan" }),
    ).toBeVisible();
    await expect(
      page.locator('a[href^="/academy/lessons/"]').first(),
    ).toBeVisible();
  });
});