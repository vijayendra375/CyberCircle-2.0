import { expect, test as setup } from "@playwright/test";

const MODERATOR = {
  email: "moderator@demo.cybercircle.example",
  password: "DemoModerator!2026",
};

/**
 * One-time moderator authentication for the Phase 5 suite (same storageState
 * pattern as the student setup, kept below the backend auth rate limit).
 * Saves e2e/.auth/moderator.json (gitignored — contains a live session
 * cookie, never committed).
 */
setup("authenticate as the demo moderator", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();

  await page.getByLabel("Email").fill(MODERATOR.email);
  await page.getByLabel("Password").fill(MODERATOR.password);
  await page.getByRole("button", { name: "Sign in" }).click();

  // The moderator lands in the workspace; any authenticated heading works.
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Welcome back" })).toHaveCount(0);

  await page.context().storageState({ path: "e2e/.auth/moderator.json" });
});