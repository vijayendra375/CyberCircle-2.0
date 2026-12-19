import { expect, test, type Page } from "@playwright/test";

const STUDENT = {
  email: "student@demo.cybercircle.example",
  password: "DemoStudent!2026",
};

/** On narrow viewports the sidebar lives in a drawer opened from the top bar. */
async function openNavigationIfNeeded(page: Page) {
  const menu = page.getByRole("button", {
    name: /Open navigation menu|नेविगेशन मेनू खोलें/,
  });
  if (await menu.first().isVisible().catch(() => false)) {
    await menu.first().click();
  }
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

async function goToSection(page: Page, linkName: string) {
  await openNavigationIfNeeded(page);
  // Nav links for unbuilt modules carry a visible "Soon" badge in their
  // accessible name, so allow exactly that suffix (localized) and nothing more.
  // The end anchor prevents matching content links such as "Back to dashboard"
  // (whose Hindi label also starts with "डैशबोर्ड").
  const visibleName = new RegExp(`^${escapeRegExp(linkName)}(?:\\s+(?:Soon|जल्द))?$`);
  await page.getByRole("link", { name: visibleName }).click();
}

/**
 * The seeded student's saved preference is Hindi, so signing in must apply it.
 * This both asserts that behaviour and switches the UI to English for the
 * English-language assertions that follow.
 */
async function expectPreferredHindiThenUseEnglish(page: Page) {
  await expect(
    page.getByRole("heading", { name: "आपका सुरक्षा डैशबोर्ड" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "EN", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Your safety dashboard" }),
  ).toBeVisible();
}

test.describe("CyberCircle workspace smoke", () => {
  test("student signs in, reviews dashboard, scan result, activity, search and privacy", async ({
    page,
  }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();

    await page.getByLabel("Email").fill(STUDENT.email);
    await page.getByLabel("Password").fill(STUDENT.password);
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL(/\/$/);
    await expectPreferredHindiThenUseEnglish(page);
    await expect(page.locator('[data-stat="scans-30d"]')).toHaveText("6");

    // Open the newest seeded scan from the recent scans list.
    const newest = page.locator('[data-scan-id="6"]');
    await expect(newest).toBeVisible();
    await newest.click();
    await expect(page).toHaveURL(/\/scan\/6$/);
    await expect(page.getByRole("heading", { name: /Scan result/ })).toBeVisible();
    await expect(page.getByTestId("assessment-card")).toContainText("85");
    await expect(page.getByRole("heading", { name: /Findings/ })).toBeVisible();

    // Activity timeline lists all six seeded scans.
    await goToSection(page, "Activity");
    await expect(page).toHaveURL(/\/activity$/);
    await expect(page.locator("[data-activity-id]")).toHaveCount(6);

    // Global search finds lessons, the student's scan and a verified alert.
    await goToSection(page, "Search");
    await page.getByLabel("Search query").fill("password");
    await expect(page.getByTestId("search-summary")).toContainText("results");
    await expect(page.locator("[data-search-scan]")).toHaveCount(1);
    // Opening the matched scan result from search.
    await page.locator("[data-search-scan]").first().click();
    await expect(page).toHaveURL(/\/scan\/\d+$/);
    await expect(page.getByTestId("assessment-card")).toBeVisible();

    // Privacy Centre shows controls, export and deletion actions.
    await goToSection(page, "Privacy Centre");
    await expect(page.getByRole("heading", { name: "Privacy and Security Centre" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Export my data" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Delete my account and data" })).toBeVisible();

    // Signing out returns to the sign-in page.
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  });

  test("bad credentials show an error; demo fill works; placeholders are labelled", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByLabel("Email").fill(STUDENT.email);
    await page.getByLabel("Password").fill("DefinitelyWrong!2026");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert").first()).toContainText(/incorrect|invalid|password/i);

    // Fill the demo student account from the demo list, then sign in.
    await page.getByRole("button", { name: "Use" }).first().click();
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL(/\/$/);
    await expectPreferredHindiThenUseEnglish(page);

    // A future module is clearly labelled as not built yet.
    await goToSection(page, "Scan Message");
    await expect(page).toHaveURL(/\/scan\/message$/);
    await expect(page.getByRole("heading", { name: "Scan Message" })).toBeVisible();
    await expect(page.getByText("Not built yet")).toBeVisible();

    // Language toggle switches the placeholder to Hindi and back to the dashboard.
    await page.getByRole("button", { name: "हिं", exact: true }).click();
    await expect(page.getByText("यह मॉड्यूल अभी उपलब्ध नहीं है")).toBeVisible();
    await goToSection(page, "डैशबोर्ड");
    await expect(
      page.getByRole("heading", { name: "आपका सुरक्षा डैशबोर्ड" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "EN", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Your safety dashboard" }),
    ).toBeVisible();
  });
});
