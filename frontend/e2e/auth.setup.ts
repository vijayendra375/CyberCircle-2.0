import { expect, test as setup } from "@playwright/test";

const STUDENT = {
  email: "student@demo.cybercircle.example",
  password: "DemoStudent!2026",
};

/**
 * One-time authentication for the whole suite (Playwright storageState).
 *
 * Why: the backend auth rate limit is 10 login POSTs/minute (D-005/D-022).
 * Signing in separately inside every test exhausts that budget and the API
 * correctly answers 429 — a real protection, not a bug. This setup project
 * signs in ONCE and saves the session cookies; the browser projects reuse
 * them, keeping login attempts far below the limit while every test still
 * exercises real authenticated flows.
 *
 * The saved state file contains a live session cookie and is gitignored
 * (frontend/e2e/.auth/). It is never committed.
 */
setup("authenticate as the demo student", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();

  await page.getByLabel("Email").fill(STUDENT.email);
  await page.getByLabel("Password").fill(STUDENT.password);
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(
    page.getByRole("heading", { name: "Your safety dashboard" }),
  ).toBeVisible();

  await page.context().storageState({ path: "e2e/.auth/student.json" });
});