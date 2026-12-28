import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const STUDENT = {
  email: "student@demo.cybercircle.example",
  password: "DemoStudent!2026",
};

/**
 * English-only product (D-024): the suite asserts English UI throughout.
 *
 * Authentication: the `setup` project signs in once and saves a storageState
 * (see e2e/auth.setup.ts) so the suite stays far below the backend auth rate
 * limit (10 login POSTs/minute). Only the dedicated login-flow test opts out
 * to an unauthenticated context.
 *
 * Re-run resilience: the dev database accumulates scans created by earlier
 * runs of this suite (message/URL scans persist; comparisons do not).
 * Assertions use lower bounds and "first item" clicks instead of exact seeded
 * counts. Scan text below deliberately avoids the word "password" so the
 * seeded search assertions stay stable across runs.
 */

/** On narrow viewports the sidebar lives in a drawer opened from the top bar. */
async function openNavigationIfNeeded(page: Page) {
  const menu = page.getByRole("button", { name: /Open navigation menu/ });
  if (await menu.first().isVisible().catch(() => false)) {
    await menu.first().click();
  }
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

async function goToSection(page: Page, linkName: string) {
  await openNavigationIfNeeded(page);
  // CC-004 regression: every navigable module is implemented, so nav links
  // must carry their EXACT accessible name — no "Soon" suffix. If a stale
  // badge is reintroduced, this strict match fails. The end anchor prevents
  // matching content links such as "Back to dashboard".
  const visibleName = new RegExp(`^${escapeRegExp(linkName)}$`);
  await page.getByRole("link", { name: visibleName }).click();
}

async function numericAtLeast(text: string | null, minimum: number): Promise<void> {
  const value = Number.parseInt(text ?? "", 10);
  expect(Number.isFinite(value)).toBe(true);
  expect(value).toBeGreaterThanOrEqual(minimum);
}

test.describe("CyberCircle workspace smoke", () => {
  test("student reviews dashboard, scan result, activity, search and privacy", async ({
    page,
  }) => {
    // Authenticated via the setup project's storageState.
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "Your safety dashboard" }),
    ).toBeVisible();

    // Seeded scans plus any created by earlier runs — stable lower bound.
    const scans30d = page.locator('[data-stat="scans-30d"]');
    await expect(scans30d).toBeVisible();
    await numericAtLeast(await scans30d.textContent(), 6);

    // Open the newest scan from the recent scans list (first item, any id).
    const newest = page.locator("[data-scan-id]").first();
    await expect(newest).toBeVisible();
    await newest.click();
    await expect(page).toHaveURL(/\/scan\/\d+$/);
    await expect(page.getByRole("heading", { name: /Scan result/ })).toBeVisible();
    await expect(page.getByTestId("assessment-card")).toBeVisible();

    // Activity timeline lists the user's scans (wait for the first item —
    // a bare count() would race the initial fetch).
    await goToSection(page, "Activity");
    await expect(page).toHaveURL(/\/activity$/);
    await expect(page.locator("[data-activity-id]").first()).toBeVisible();
    expect(await page.locator("[data-activity-id]").count()).toBeGreaterThanOrEqual(1);

    // Global search finds lessons, the student's scan and verified alerts.
    await goToSection(page, "Search");
    await page.getByLabel("Search query").fill("password");
    await expect(page.getByTestId("search-summary")).toContainText("results");
    // Opening a matched scan result from search (the seeded credential-phishing
    // scan always matches "password").
    const hit = page.locator("[data-search-scan]").first();
    await expect(hit).toBeVisible();
    await hit.click();
    await expect(page).toHaveURL(/\/scan\/\d+$/);
    await expect(page.getByTestId("assessment-card")).toBeVisible();

    // Privacy Centre shows controls, export and deletion actions.
    await goToSection(page, "Privacy Centre");
    await expect(
      page.getByRole("heading", { name: "Privacy and Security Centre" }),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Export my data" })).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Delete my account and data" }),
    ).toBeVisible();
  });

  test.describe("login flows (unauthenticated)", () => {
    // Opt out of the shared session: these tests exercise the login page
    // itself, which redirects already-authenticated visitors away.
    test.use({ storageState: { cookies: [], origins: [] } });

    test("bad credentials show an error; demo fill signs in; sign out returns to login", async ({
      page,
    }) => {
      await page.goto("/login");
      await page.getByRole("link", { name: "Forgot your password?" }).click();
      await expect(page).toHaveURL(/\/forgot-password$/);
      await expect(page.getByRole("heading", { name: "Reset your password" })).toBeVisible();
      await page.getByRole("link", { name: "Back to sign in" }).click();
      await expect(page).toHaveURL(/\/login$/);
      await page.getByLabel("Email").fill(STUDENT.email);
      await page.getByLabel("Password").fill("DefinitelyWrong!2026");
      await page.getByRole("button", { name: "Sign in" }).click();
      await expect(page.getByRole("alert").first()).toContainText(/incorrect|invalid|password/i);

      // Fill the demo student account from the demo list, then sign in.
      await page.getByRole("button", { name: "Use" }).first().click();
      await page.getByRole("button", { name: "Sign in" }).click();
      await expect(page).toHaveURL(/\/$/);
      await expect(
        page.getByRole("heading", { name: "Your safety dashboard" }),
      ).toBeVisible();

      // Signing out revokes this session and returns to the sign-in page.
      await page.getByRole("button", { name: "Sign out" }).click();
      await expect(page).toHaveURL(/\/login/);
      await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
    });
  });

  test("message scanner analyses a suspicious message end to end", async ({ page }) => {
    await page.goto("/scan/message");
    await expect(page.getByRole("heading", { name: "Scan a Message" })).toBeVisible();

    // Validation state: nothing to analyse yet, so the action is disabled.
    await expect(page.getByRole("button", { name: "Analyze message" })).toBeDisabled();

    await page.getByRole("textbox", { name: "Message text", exact: true }).fill(
      "Send me your OTP immediately to verify your account.",
    );
    await page.getByRole("button", { name: "Analyze message" }).click();

    // Result: persisted scan with a medium-or-higher verdict and findings.
    await expect(page.locator("[data-scan-id]")).toBeVisible();
    const score = page.getByTestId("scan-score");
    await expect(score).toBeVisible();
    await numericAtLeast(await score.textContent(), 25);
    await expect(page.getByText(/Findings/)).toBeVisible();
    await expect(
      page.getByText("OTP/one-time code/PIN mentioned or requested"),
    ).toBeVisible();

    // A new scan resets the form (the button appears in the result header and
    // at the bottom — use the first).
    await page.getByRole("button", { name: "New scan" }).first().click();
    await expect(page.getByRole("textbox", { name: "Message text", exact: true })).toHaveValue("");
    await expect(page.getByRole("button", { name: "Analyze message" })).toBeDisabled();
  });

  test("URL scanner analyses a lookalike domain without fetching it", async ({ page }) => {
    await page.goto("/scan/url");
    await expect(page.getByRole("heading", { name: "Scan a Link" })).toBeVisible();

    // The safety note is visible before submitting.
    await expect(page.getByText(/never visits, fetches, or resolves/)).toBeVisible();

    await page.getByRole("textbox", { name: "URL", exact: true }).fill("https://paypa1.com/secure-login");
    await page.getByRole("button", { name: "Analyze URL" }).click();

    await expect(page.locator("[data-scan-id]")).toBeVisible();
    const score = page.getByTestId("scan-score");
    await numericAtLeast(await score.textContent(), 25);
    // The typosquatting finding names the brand comparison.
    await expect(page.getByText("Typosquatting (edit distance 1)").first()).toBeVisible();
    // The submitted URL is preserved verbatim as data (never a link). The raw
    // and normalized forms are identical here, so match the first occurrence.
    await expect(page.getByText("https://paypa1.com/secure-login").first()).toBeVisible();
    // Honest reputation state (feature 19-A2).
    await expect(page.getByText("Reputation data unavailable")).toBeVisible();
  });

  test("comparison shows shared and differing indicators for messages and URLs", async ({
    page,
  }) => {
    await page.goto("/scan/compare");
    await expect(page.getByRole("heading", { name: "Compare Scans" })).toBeVisible();

    // --- Messages ---
    await expect(
      page.getByRole("button", { name: "Compare", exact: true }),
    ).toBeDisabled();
    await page.getByLabel("Message A").fill("Send me your OTP to verify your account.");
    await page.getByLabel("Message B").fill("Hey! Are we still meeting for lunch at 1pm?");
    await page.getByRole("button", { name: "Compare", exact: true }).click();

    await expect(page.getByTestId("compare-result")).toBeVisible();
    const scores = page.locator("[data-compare-score]");
    await expect(scores).toHaveCount(2);
    await numericAtLeast(await scores.nth(0).textContent(), 25);
    expect(Number.parseInt((await scores.nth(1).textContent()) ?? "", 10)).toBe(0);
    // Side A (credential archetype) differs from the clean side B; nothing shared.
    await expect(page.getByTestId("compare-shared-count")).toHaveText("0");
    expect(
      Number(await page.getByTestId("compare-only-a-count").textContent()),
    ).toBeGreaterThanOrEqual(2);
    await expect(page.getByTestId("compare-only-b-count")).toHaveText("0");
    // The finding title appears in the side card and the indicator chip.
    await expect(page.getByText("Credential verification demand").first()).toBeVisible();

    // --- URLs ---
    await page.getByRole("tab", { name: "Links" }).click();
    await page.getByLabel("URL A").fill("https://paypa1.com/");
    await page.getByLabel("URL B").fill("https://www.google.com/");
    await page.getByRole("button", { name: "Compare", exact: true }).click();

    await expect(page.getByTestId("compare-result")).toBeVisible();
    const urlScores = page.locator("[data-compare-score]");
    await expect(urlScores).toHaveCount(2);
    await numericAtLeast(await urlScores.nth(0).textContent(), 25);
    expect(Number.parseInt((await urlScores.nth(1).textContent()) ?? "", 10)).toBe(0);
    await expect(page.getByText("Typosquatting (edit distance 1)").first()).toBeVisible();
  });
});

test("enforces a fresh nonce-based Content Security Policy without browser violations", async ({ page }) => {
  await page.addInitScript(() => {
    const state = window as unknown as { __cspViolations?: Array<{ directive: string; blockedURI: string }> };
    state.__cspViolations = [];
    document.addEventListener("securitypolicyviolation", (event) => {
      state.__cspViolations?.push({
        directive: event.violatedDirective,
        blockedURI: event.blockedURI,
      });
    });
  });
  const response = await page.goto("/");
  expect(response).not.toBeNull();
  const headers = response!.headers();
  const policy = headers["content-security-policy"] ?? "";
  expect(policy.length).toBeGreaterThan(0);
  expect(headers["content-security-policy-report-only"]).toBeUndefined();
  expect(policy).toContain("object-src 'none'");
  expect(policy).toContain("frame-ancestors 'none'");
  expect(policy).not.toMatch(/script-src[^;]*'unsafe-inline'/);
  expect(policy).not.toMatch(/script-src[^;]*'unsafe-eval'/);

  const nonceMatch = policy.match(/script-src[^;]*'nonce-([^']+)'/);
  expect(nonceMatch).not.toBeNull();
  const expectedNonce = nonceMatch![1];
  // CSP nonces are required for executable inline scripts. Next.js may also
  // emit non-executable data scripts (for example application/json); those
  // are not JavaScript execution sinks and do not require a script nonce.
  const inlineScripts = await page.locator("script:not([src])").evaluateAll((scripts) =>
    scripts
      .filter((script) => (script.textContent ?? "").trim().length > 0)
      .filter((script) => {
        const type = (script.getAttribute("type") ?? "").trim().toLowerCase();
        return (
          type === "" ||
          type === "module" ||
          type === "text/javascript" ||
          type === "application/javascript" ||
          type === "text/ecmascript" ||
          type === "application/ecmascript"
        );
      })
      // Browsers intentionally hide nonce content from getAttribute().
      .map((script) => (script as HTMLScriptElement).nonce),
  );
  expect(inlineScripts.length).toBeGreaterThan(0);
  expect(inlineScripts.every((nonce) => nonce === expectedNonce)).toBe(true);

  const firstViolations = await page.evaluate(() => {
    const state = window as unknown as {
      __cspViolations?: Array<{ directive: string; blockedURI: string }>;
    };
    return state.__cspViolations ?? [];
  });
  expect(firstViolations).toEqual([]);

  const secondResponse = await page.reload();
  const secondPolicy = secondResponse?.headers()["content-security-policy"] ?? "";
  const secondNonce = secondPolicy.match(/script-src[^;]*'nonce-([^']+)'/)?.[1];
  expect(secondNonce).toBeTruthy();
  expect(secondNonce).not.toBe(expectedNonce);

  const violations = await page.evaluate(() => {
    const state = window as unknown as {
      __cspViolations?: Array<{ directive: string; blockedURI: string }>;
    };
    return state.__cspViolations ?? [];
  });
  expect(violations).toEqual([]);
});


test("Scam Rescue guides every incident path and redacts complaint notes", async ({ page }) => {
  await page.goto("/rescue");
  await expect(page.getByRole("heading", { name: "Scam Rescue" })).toBeVisible();

  const paths = [
    { choice: "I clicked a suspicious link", heading: "If you clicked a suspicious link" },
    { choice: "I sent money", heading: "If you sent money to a suspected scammer" },
    { choice: "I shared an OTP or password", heading: "If you shared an OTP, password, PIN, or account details" },
    { choice: "I installed an app", heading: "If you installed an app sent by someone you do not trust" },
  ];

  for (const [index, pathCase] of paths.entries()) {
    const choice = page.getByRole("button", { name: pathCase.choice });
    await choice.click();
    await expect(choice).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("heading", { name: pathCase.heading })).toBeVisible();
    await expect(page.getByTestId("rescue-steps").locator("li")).toHaveCount(4);
    await expect(page.getByRole("link", { name: "Call 1930" })).toHaveAttribute("href", "tel:1930");
    await expect(page.getByRole("link", { name: "Official cybercrime portal" })).toHaveAttribute(
      "href",
      "https://cybercrime.gov.in/",
    );

    if (index === 0) {
      await page.getByLabel(/Incident notes/).fill(
        "OTP is 123456, password: demo-secret, contact +919876543210, UPI demo@okaxis, https://phish.example",
      );
      const summary = await page.getByTestId("rescue-summary").textContent();
      expect(summary).toContain("[REDACTED]");
      expect(summary).toContain("[PHONE]");
      expect(summary).toContain("[UPI ID]");
      expect(summary).toContain("[LINK]");
      expect(summary).not.toContain("123456");
      expect(summary).not.toContain("demo-secret");
      expect(summary).not.toContain("9876543210");
      expect(summary).not.toContain("demo@okaxis");
      expect(summary).not.toContain("phish.example");
    }
  }
});


test("public landing and no-login demo scanner complete message and URL journeys", async ({ browser }) => {
  // Use a clean browser context: the default Chromium project is authenticated
  // by the shared setup fixture, but this journey must prove public access.
  // Explicitly clear the project's authenticated storageState. A raw
  // browser.newContext() may inherit Playwright's configured context options
  // in some runners, which would silently turn this into an authenticated test.
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  });
  try {
    const page = await context.newPage();
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Pause before you trust a message or link." })).toBeVisible();
    await page.getByRole("link", { name: "Try a free demo scan" }).click();
    await expect(page).toHaveURL(/\/demo$/);
    await expect(page.getByRole("heading", { name: "Try a scam scan" })).toBeVisible();

    await page.getByLabel("Message text").fill(
      "Your SBI account will be blocked today. Complete KYC and share your OTP at https://sbi-kyc-update.xyz/login",
    );
    await page.getByRole("button", { name: "Analyze" }).click();
    await expect(page.getByTestId("demo-result")).toBeVisible();
    await expect(page.getByRole("heading", { name: /HIGH|CRITICAL/ })).toBeVisible();

    await page.getByRole("button", { name: "Link" }).click();
    await page.getByLabel("URL string").fill("https://paytm-kyc-update.xyz/login");
    await page.getByRole("button", { name: "Analyze" }).click();
    await expect(page.getByTestId("demo-result")).toBeVisible();
    await expect(page.getByText("Brand token combined with account lure")).toBeVisible();

    const cookies = await context.cookies();
    expect(cookies.some((cookie) => cookie.name === "cybercircle_session")).toBe(false);
  } finally {
    await context.close();
  }
});


test("public pages pass WCAG 2.1 AA checks and fit a 360px viewport", async ({ browser }) => {
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
    viewport: { width: 360, height: 800 },
  });
  try {
    const page = await context.newPage();
    const pages = [
      { path: "/", heading: "Pause before you trust a message or link.", screenshot: "public-landing-360.png" },
      { path: "/demo", heading: "Try a scam scan", screenshot: "public-demo-360.png" },
      { path: "/rescue", heading: "Scam Rescue", screenshot: "scam-rescue-360.png" },
    ];

    for (const item of pages) {
      await page.goto(item.path);
      await expect(page.getByRole("heading", { name: item.heading })).toBeVisible();
      const hasHorizontalOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(hasHorizontalOverflow, `horizontal overflow at ${item.path}`).toBe(false);

      const accessibility = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      expect(
        accessibility.violations.map((violation) => ({
          id: violation.id,
          impact: violation.impact,
          nodes: violation.nodes.length,
        })),
      ).toEqual([]);

      await page.screenshot({
        path: `test-results/screenshots/${item.screenshot}`,
        fullPage: true,
      });
    }

    await page.getByRole("button", { name: "I sent money" }).focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "If you sent money to a suspected scammer" })).toBeVisible();
    const rescueAccessibility = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(rescueAccessibility.violations.map((violation) => violation.id)).toEqual([]);
  } finally {
    await context.close();
  }
});

test.describe("password recovery request UI", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("shows the same confirmation after a reset request", async ({ page }) => {
    let requests = 0;
    await page.route("**/password-reset/request", async (route) => {
      requests += 1;
      await route.fulfill({
        status: 202,
        contentType: "application/json",
        body: JSON.stringify({
          message: "If an eligible account exists for this address, reset instructions will be sent.",
        }),
      });
    });

    await page.goto("/forgot-password");
    await page.getByLabel("Email address").fill("unknown@example.org");
    await page.getByRole("button", { name: "Send reset instructions" }).click();
    await expect(page.getByRole("status")).toContainText(
      "The response is the same whether or not an account exists.",
    );
    expect(requests).toBe(1);
  });
});

