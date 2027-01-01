import { AxeBuilder } from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

/**
 * Automated accessibility scanning (axe-core).
 *
 * Runs the WCAG 2.1/2.2 A + AA rule sets over every primary route on both
 * browser projects (desktop + mobile viewport). Critical and serious
 * violations fail the suite; moderate/minor findings are reported as
 * console info for triage but do not block.
 *
 * This is an automated scan, NOT a full WCAG audit: manual assistive-
 * technology testing and expert review remain out of scope (documented in
 * the final report).
 */

const AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

const AUTHENTICATED_ROUTES = [
  "/",
  "/activity",
  "/search",
  "/scan/message",
  "/scan/url",
  "/scan/compare",
  "/academy",
  "/academy/quiz",
  "/academy/scenarios",
  "/assistant",
  "/profile",
  "/privacy",
  "/community",
  "/threats",
];

const EMPTY_STATE = { cookies: [], origins: [] };

async function scanRoute(page: import("@playwright/test").Page, route: string) {
  await page.goto(route);
  // Let client-side data fetches settle so the scanned DOM is the real one.
  await page.waitForTimeout(1200);

  const results = await new AxeBuilder({ page }).withTags(AXE_TAGS).analyze();

  const blocking = results.violations.filter(
    (violation) => violation.impact === "critical" || violation.impact === "serious",
  );
  const advisory = results.violations.filter(
    (violation) => violation.impact !== "critical" && violation.impact !== "serious",
  );

  for (const violation of advisory) {
    console.info(
      `[axe info] ${route} :: ${violation.id} (${violation.impact ?? "unknown"}) × ${violation.nodes.length}`,
    );
  }

  expect(
    blocking.map(
      (violation) =>
        `${violation.id} (${violation.impact}): ${violation.help} — ` +
        violation.nodes
          .slice(0, 3)
          .map((node) => node.target.join(" "))
          .join(" | "),
    ),
    `axe critical/serious violations on ${route}`,
  ).toEqual([]);
}

test.describe("accessibility: authenticated workspace routes", () => {
  // Uses the student storageState from the `setup` project (a project
  // dependency), so no extra logins are spent against the rate limit.
  for (const route of AUTHENTICATED_ROUTES) {
    test(`no critical/serious axe violations on ${route}`, async ({ page }) => {
      await scanRoute(page, route);
    });
  }
});

test.describe("accessibility: moderator workspace", () => {
  test.use({ storageState: "e2e/.auth/moderator.json" });

  test("no critical/serious axe violations on /moderation", async ({ page }) => {
    await scanRoute(page, "/moderation");
  });
});

test.describe("accessibility: unauthenticated pages", () => {
  test.use({ storageState: EMPTY_STATE });

  for (const route of ["/login", "/register"]) {
    test(`no critical/serious axe violations on ${route}`, async ({ page }) => {
      await scanRoute(page, route);
    });
  }
});

test.describe("mobile layout and keyboard accessibility", () => {
  for (const route of ["/", "/scan/message", "/scan/url", "/academy", "/profile"]) {
    test(`mobile document has no horizontal overflow on ${route}`, async ({ page }, testInfo) => {
      test.skip(testInfo.project.name !== "mobile-chromium", "mobile viewport regression");
      await page.goto(route);
      const dimensions = await page.evaluate(() => ({ client: document.documentElement.clientWidth, scroll: document.documentElement.scrollWidth }));
      expect(dimensions.scroll, `document overflow on ${route}`).toBeLessThanOrEqual(dimensions.client + 1);
    });
  }
  test("mobile buttons and form controls meet 24px minimum target dimensions", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "mobile-chromium", "mobile viewport regression");
    await page.goto("/scan/message");
    const undersized = await page.locator("button, input, select, textarea, [role=button]").evaluateAll((elements) => elements.filter((element) => {
      const rect = element.getBoundingClientRect(); const style = getComputedStyle(element);
      return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0 && (rect.width < 24 || rect.height < 24);
    }).map((element) => ({ tag: element.tagName.toLowerCase(), width: Math.round(element.getBoundingClientRect().width), height: Math.round(element.getBoundingClientRect().height) })));
    expect(undersized).toEqual([]);
  });
  test("keyboard Tab reaches a visible interactive element", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "mobile-chromium", "mobile viewport regression");
    await page.goto("/scan/message");
    let visibleFocus = false;
    // A mobile viewport can expose a longer focus sequence (for example,
    // skip links and responsive navigation). Walk a bounded number of Tab
    // stops rather than assuming the first stop is the page's main control.
    for (let stop = 0; stop < 12 && !visibleFocus; stop += 1) {
      await page.keyboard.press("Tab");
      visibleFocus = await page.evaluate(() => {
        const element = document.activeElement;
        if (!(element instanceof HTMLElement) || element === document.body) return false;
        const rect = element.getBoundingClientRect();
        const style = getComputedStyle(element);
        return rect.width > 0 && rect.height > 0 && style.visibility !== "hidden" && style.display !== "none";
      });
    }
    expect(visibleFocus, "Tab should reach a visible focusable control within 12 stops").toBe(true);
  });
});

