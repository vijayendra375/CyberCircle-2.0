import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import CommunityPage from "@/app/(workspace)/community/page";
import ModerationPage from "@/app/(workspace)/moderation/page";
import ThreatsPage from "@/app/(workspace)/threats/page";
import { SourceStateBadge } from "@/components/threats/SourceStateBadge";
import { StatusChip } from "@/components/community/StatusChip";
import { ThreatItemCard } from "@/components/threats/ThreatItemCard";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { setCsrfToken } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";
import type { ThreatItemData } from "@/lib/community-api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/community",
  useParams: () => ({}),
  redirect: vi.fn(),
}));

const fetchMock = vi.fn();

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function notFound(): Response {
  return json({ error: { code: "not_found", message: "Not found.", details: [], request_id: null } }, 404);
}

const student = {
  id: 1,
  email: "student@demo.cybercircle.example",
  display_name: "Asha",
  role: "student",
  preferred_language: "en",
  created_at: "2026-03-15T10:30:00Z",
};

const moderator = { ...student, id: 2, email: "moderator@demo.cybercircle.example", role: "moderator" };

const meOk = (user: typeof student) => ({
  user,
  csrf_token: "csrf-phase5",
  session_expires_at: "2026-03-22T10:30:00Z",
});

function renderPage(page: React.ReactElement) {
  return render(
    <I18nProvider>
      <AuthProvider>
        {page}
      </AuthProvider>
    </I18nProvider>,
  );
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  setCsrfToken(null);
});

afterEach(() => {
  vi.unstubAllGlobals();
  setCsrfToken(null);
});

// --------------------------------------------------------------------------- //
// Presentational components
// --------------------------------------------------------------------------- //

describe("StatusChip", () => {
  it.each([
    ["pending", "Pending review"],
    ["approved", "Verified (approved)"],
    ["rejected", "Not published (rejected)"],
  ] as const)("renders %s with text and icon (never colour-only)", (status, label) => {
    render(<I18nProvider><StatusChip status={status} /></I18nProvider>);
    expect(screen.getByText(label)).toBeInTheDocument();
  });
});

describe("SourceStateBadge", () => {
  it.each([
    ["live", "Live"],
    ["cached", "Cached"],
    ["sample", "Synthetic demonstration"],
    ["unavailable", "Unavailable"],
  ] as const)("labels the %s state honestly", (state, label) => {
    render(<I18nProvider><SourceStateBadge state={state} /></I18nProvider>);
    expect(screen.getByText(label)).toBeInTheDocument();
  });
});

describe("ThreatItemCard", () => {
  const item: ThreatItemData = {
    id: 1,
    source: "sample",
    source_id: "s-1",
    title: "Published advisory about phishing kits",
    category: "phishing",
    summary: "A published report describing phishing kits in the wild.",
    advisory_url: "https://example.invalid/advisory/1",
    published_at: "2026-12-05T08:00:00Z",
    fetched_at: "2026-12-10T08:00:00Z",
    freshness: "stale",
    confidence: 0.42,
    limitations: "Sample data; not a live feed.",
    educational_note: "Verify unexpected payment requests calmly.",
    state: "sample",
  };

  it("shows source, timestamps, confidence, limitations and a safe advisory link", () => {
    render(<I18nProvider><ThreatItemCard item={item} /></I18nProvider>);
    expect(screen.getByText("Published advisory about phishing kits")).toBeInTheDocument();
    expect(screen.getByText(/42%/)).toBeInTheDocument();
    expect(screen.getByText(/Sample data; not a live feed\./)).toBeInTheDocument();
    expect(screen.getByText(/What this means for you/)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /Read the authoritative advisory/ });
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link).toHaveAttribute("href", "https://example.invalid/advisory/1");
  });

  it("renders a non-http(s) advisory URL as inert text, never a clickable link", () => {
    render(
      <I18nProvider>
        <ThreatItemCard item={{ ...item, advisory_url: "javascript:alert(1)" }} />
      </I18nProvider>,
    );
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText(/Read the authoritative advisory/)).toBeInTheDocument();
  });

  it("uses published-report wording, never 'observed attack'", () => {
    const { container } = render(<I18nProvider><ThreatItemCard item={item} /></I18nProvider>);
    expect(container.textContent).not.toMatch(/observed attack/i);
  });
});

// --------------------------------------------------------------------------- //
// Community page
// --------------------------------------------------------------------------- //

describe("Community page", () => {
  it("shows an honest not-connected state when the Phase 5 backend is absent", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/community/alerts")) return Promise.resolve(notFound());
      if (url.includes("/community/reports/mine")) return Promise.resolve(notFound());
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    renderPage(<CommunityPage />);

    await screen.findByRole("heading", { name: "Community Threat Radar" });
    await screen.findByText(/The Community backend API is not connected/);
    // No fake alerts are ever shown.
    expect(screen.queryByText(/Verified by moderator/)).not.toBeInTheDocument();
    expect(screen.getByText("You have not submitted any community reports yet.")).toBeInTheDocument();
  });

  it("validates the submission form locally before any request", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/community/alerts")) return Promise.resolve(notFound());
      if (url.includes("/community/reports/mine")) return Promise.resolve(notFound());
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const browser = userEvent.setup();
    renderPage(<CommunityPage />);
    await screen.findByRole("heading", { name: "Community Threat Radar" });

    await browser.click(screen.getByRole("button", { name: "Submit report" }));
    expect(await screen.findByText("Choose a category.")).toBeInTheDocument();
    expect(screen.getByText("Please write at least 20 characters.")).toBeInTheDocument();
  });

  it("reports an honest error (never success) when submitting without a backend", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/community/alerts")) return Promise.resolve(notFound());
      if (url.includes("/community/reports/mine") && method === "GET") {
        return Promise.resolve(notFound());
      }
      if (url.endsWith("/community/reports") && method === "POST") {
        return Promise.resolve(notFound());
      }
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    const browser = userEvent.setup();
    renderPage(<CommunityPage />);
    await screen.findByRole("heading", { name: "Community Threat Radar" });

    await browser.selectOptions(screen.getByLabelText(/What kind of message was it\?/), "impersonation");
    await browser.type(
      screen.getByLabelText(/What happened\?/),
      "A message pretended to be my school and asked for my OTP.",
    );
    await browser.click(screen.getByRole("button", { name: "Submit report" }));

    // The failure is reported honestly — no success message is fabricated.
    // (The page banner and the submission feedback both state this; assert
    // at least one, and never a fabricated success.)
    const honestMessages = await screen.findAllByText(
      /The Community backend API is not connected/,
    );
    expect(honestMessages.length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText(/Report submitted\./)).not.toBeInTheDocument();
  });

  it("renders verified alerts with the moderator label and a successful submission flow", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/community/alerts")) {
        return Promise.resolve(
          json({
            items: [
              {
                id: 3,
                title: "Fake scholarship payment requests",
                summary: "Synthetic demo alert about fee requests.",
                severity: "high",
                category: "payment_pressure",
                cluster_size: 3,
                published_at: "2026-12-01T10:00:00Z",
                expires_at: null,
                stale: false,
              },
            ],
            total: 1,
            page: 1,
          }),
        );
      }
      if (url.includes("/community/reports/mine") && method === "GET") {
        return Promise.resolve(
          json({
            reports: [
              {
                id: 8,
                category: "impersonation",
                status: "pending",
                submitted_at: "2026-12-18T10:00:00Z",
                cluster_label: null,
                cluster_size: null,
              },
            ],
          }),
        );
      }
      if (url.endsWith("/community/reports") && method === "POST") {
        return Promise.resolve(json({ report_id: 9, status: "pending" }));
      }
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    const browser = userEvent.setup();
    renderPage(<CommunityPage />);

    // Verified alert is labelled, with cluster size and verification date.
    await screen.findByText("Fake scholarship payment requests");
    expect(screen.getByText(/Verified by moderator/)).toBeInTheDocument();
    expect(screen.getByText("3 similar reports")).toBeInTheDocument();

    // A valid submission reports the real pending outcome.
    await browser.selectOptions(screen.getByLabelText(/What kind of message was it\?/), "suspicious_links");
    await browser.type(
      screen.getByLabelText(/What happened\?/),
      "Someone sent a link claiming my account was locked and asked me to log in.",
    );
    await browser.click(screen.getByRole("button", { name: "Submit report" }));
    expect(
      await screen.findByText(/Report submitted\. It is now pending moderator review/),
    ).toBeInTheDocument();

    // The new report appears in "Your reports" as pending (never verified).
    await waitFor(() => {
      expect(screen.getByText("Pending review")).toBeInTheDocument();
    });
  });

  it("CC-005: the alerts empty state uses the alerts-specific message, never the delete-own note", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/community/alerts")) {
        return Promise.resolve(json({ items: [], total: 0, page: 1 }));
      }
      if (url.includes("/community/reports/mine") && method === "GET") {
        return Promise.resolve(json({ reports: [] }));
      }
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    renderPage(<CommunityPage />);

    const alertsRegion = await screen.findByRole("region", {
      name: "Verified community alerts",
    });
    await within(alertsRegion).findByText(/No verified alerts right now/);
    expect(
      within(alertsRegion).getByText(
        /Verified alerts appear here after a moderator approves/,
      ),
    ).toBeInTheDocument();
    // The delete-own-submissions note belongs to the submission form, not
    // the alerts empty state (CC-005 defect).
    expect(
      within(alertsRegion).queryByText(/You can delete your own submissions/),
    ).toBeNull();
    // …and it still appears exactly where it belongs: beside the submit button.
    expect(
      screen.getByText(/You can delete your own submissions here at any time/),
    ).toBeInTheDocument();
  });
});

describe("Community page — Phase 5 backend integration", () => {
  const myReport = {
    id: 55,
    category: "impersonation",
    status: "pending" as const,
    submitted_at: "2026-12-18T10:00:00Z",
    cluster_label: null,
    cluster_size: null,
  };

  it("deletes a report through the confirmation modal with server-confirmed success", async () => {
    // Stateful mock: the report exists until the first DELETE, then the
    // refetched "mine" list is empty (mirrors the real server behaviour).
    let deleted = false;
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/community/alerts")) return Promise.resolve(notFound());
      if (url.includes("/community/reports/mine") && method === "GET") {
        return Promise.resolve(json({ reports: deleted ? [] : [myReport] }));
      }
      if (url.includes("/community/reports/55") && method === "DELETE") {
        deleted = true;
        return Promise.resolve(json({ deleted: true }));
      }
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    const browser = userEvent.setup();
    renderPage(<CommunityPage />);
    await screen.findByRole("heading", { name: "Community Threat Radar" });
    await screen.findByText("Pending review");

    await browser.click(screen.getByRole("button", { name: "Delete" }));
    await screen.findByRole("heading", { name: "Delete this report?" });
    await browser.click(screen.getByRole("button", { name: /Yes, delete/ }));

    // Success only after the server confirmed; the item leaves the list.
    await screen.findByText("Report deleted.");
    await waitFor(() => {
      expect(screen.queryByText("Pending review")).not.toBeInTheDocument();
    });
  });

  it("reports a 404 deletion without exposing ownership information", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/community/alerts")) return Promise.resolve(notFound());
      if (url.includes("/community/reports/mine") && method === "GET") {
        return Promise.resolve(json({ reports: [myReport] }));
      }
      if (url.includes("/community/reports/55") && method === "DELETE") {
        return Promise.resolve(notFound());
      }
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    const browser = userEvent.setup();
    renderPage(<CommunityPage />);
    await screen.findByText("Pending review");
    await browser.click(screen.getByRole("button", { name: "Delete" }));
    await browser.click(screen.getByRole("button", { name: /Yes, delete/ }));
    await screen.findByText("That report no longer exists.");
  });

  it("shows the duplicate message when the backend reports a 409 conflict", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/community/alerts")) return Promise.resolve(notFound());
      if (url.includes("/community/reports/mine")) return Promise.resolve(notFound());
      if (url.endsWith("/community/reports") && method === "POST") {
        return Promise.resolve(
          json(
            {
              error: {
                code: "conflict",
                message: "This exact report has already been submitted.",
                details: [],
                request_id: null,
              },
            },
            409,
          ),
        );
      }
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    const browser = userEvent.setup();
    renderPage(<CommunityPage />);
    await screen.findByRole("heading", { name: "Community Threat Radar" });
    await browser.selectOptions(
      screen.getByLabelText(/What kind of message was it\?/),
      "impersonation",
    );
    await browser.type(
      screen.getByLabelText(/What happened\?/),
      "A duplicate of an existing synthetic report for testing.",
    );
    await browser.click(screen.getByRole("button", { name: "Submit report" }));
    await screen.findByText(/A very similar report was already submitted/);
  });

  it("validates the alias against the backend rule before submitting", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/community/alerts")) return Promise.resolve(notFound());
      if (url.includes("/community/reports/mine")) return Promise.resolve(notFound());
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const browser = userEvent.setup();
    renderPage(<CommunityPage />);
    await screen.findByRole("heading", { name: "Community Threat Radar" });

    // Invalid alias (too short + illegal characters) blocks submission.
    await browser.type(screen.getByLabelText(/Alias \(optional\)/), "a!");
    await browser.click(screen.getByRole("button", { name: "Submit report" }));
    await screen.findByText(/Use 3–60 characters/);
  });
});

// --------------------------------------------------------------------------- //
// Moderation page (role-gated)
// --------------------------------------------------------------------------- //

describe("Moderation page", () => {
  it("denies access to non-moderators", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    renderPage(<ModerationPage />);
    await screen.findByRole("heading", { name: /Moderator access only/ });
    expect(screen.queryByText("Moderation workspace")).not.toBeInTheDocument();
  });

  it("shows the honest not-connected state to a moderator when the API is absent", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(moderator)));
      if (url.includes("/community/moderation/queue")) return Promise.resolve(notFound());
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    renderPage(<ModerationPage />);
    await screen.findByRole("heading", { name: "Moderation workspace" });
    await screen.findByText(/The Community backend API is not connected/);
    // No simulated moderation success anywhere.
    expect(screen.queryByText(/Approved — a verified alert was published\./)).not.toBeInTheDocument();
  });

  it("allows an admin to open the moderation workspace (server enforces roles)", async () => {
    const admin = { ...student, id: 3, role: "admin" };
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(admin)));
      if (url.includes("/community/moderation/queue")) return Promise.resolve(notFound());
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    renderPage(<ModerationPage />);
    await screen.findByRole("heading", { name: "Moderation workspace" });
    expect(screen.queryByText(/Moderator access only/)).not.toBeInTheDocument();
  });

  it("wraps long cluster labels instead of overflowing the mobile viewport", async () => {
    const longLabel =
      "synthetic-lifecycle-abcdefghij: a message pretended to be my school and asked for an OTP and a small fee";
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(moderator)));
      if (url.includes("/community/moderation/queue")) {
        return Promise.resolve(
          json({
            items: [
              {
                id: 901,
                alias: "student-demo-01",
                category: "impersonation",
                content_redacted: "Redacted test content.",
                submitted_at: "2026-12-20T07:16:00Z",
                cluster_label: longLabel,
                cluster_size: 4,
              },
            ],
            total: 1,
            page: 1,
          }),
        );
      }
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    renderPage(<ModerationPage />);
    const badge = await screen.findByText(
      (content) => content.includes("a message pretended to be my school") && content.endsWith("· 4"),
    );
    // User-derived cluster text must wrap; nowrap pushed the mobile layout
    // viewport wider than the screen and broke scrolling/click targeting.
    expect(badge.className).toContain("whitespace-normal");
    expect(badge.className).toContain("break-words");
    expect(badge.className).toContain("max-w-full");
    expect(badge.className).not.toContain("whitespace-nowrap");
  });
});

// --------------------------------------------------------------------------- //
// Threats page — honest refresh outcomes
// --------------------------------------------------------------------------- //

describe("Threats page", () => {
  const sampleItem: ThreatItemData = {
    id: 1,
    source: "sample-advisory",
    source_id: "sample-1",
    title: "Sample advisory about phishing kits",
    category: "phishing",
    summary: "Clearly-labelled demonstration item.",
    advisory_url: null,
    published_at: "2026-12-05T08:00:00Z",
    fetched_at: "2026-12-10T08:00:00Z",
    freshness: "stale",
    confidence: 0.4,
    limitations: "Sample data; not a live feed.",
    educational_note: null,
    state: "sample",
  };

  function mockThreats(refreshStatus: string) {
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(json(meOk(moderator)));
      }
      if (url.includes("/threats/status")) {
        return Promise.resolve(
          json({
            provider_configured: false,
            mode: "sample",
            last_refreshed_at: null,
            ttl_minutes: null,
            items_count: 1,
          }),
        );
      }
      if (url.includes("/threats/items")) {
        return Promise.resolve(json({ items: [sampleItem], total: 1, page: 1 }));
      }
      if (url.endsWith("/threats/refresh") && method === "POST") {
        return Promise.resolve(json({ status: refreshStatus, items_count: 1, refreshed_at: null }));
      }
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });
  }

  it("shows the synthetic demonstration state honestly", async () => {
    mockThreats("no_provider");
    renderPage(<ThreatsPage />);
    await screen.findByRole("heading", { name: "Threat intelligence monitor" });
    await screen.findByText("Synthetic demonstration");
    await screen.findByText("Sample advisory about phishing kits");
    // Wording discipline note is always visible.
    expect(screen.getByText(/published reports about threats in the wild/)).toBeInTheDocument();
  });

  it("never presents a no_provider refresh as success", async () => {
    mockThreats("no_provider");
    const browser = userEvent.setup();
    renderPage(<ThreatsPage />);
    // Wait for the initial feeds to settle so the button is stable before clicking.
    const refreshButton = await screen.findByRole("button", { name: "Refresh now" });
    expect(refreshButton).not.toBeDisabled();
    await browser.click(refreshButton);
    // The refresh is async (fetch -> state update); wait for the honest
    // no_provider outcome rather than asserting on a pending render.
    await screen.findByText(/No feed provider is configured/);
    expect(screen.queryByText("Refresh completed.")).not.toBeInTheDocument();
    // The refresh must complete and re-enable the button (no stuck loading state).
    expect(
      await screen.findByRole("button", { name: "Refresh now" }),
    ).not.toBeDisabled();
  });

  it("reports throttled refreshes honestly", async () => {
    mockThreats("throttled");
    const browser = userEvent.setup();
    renderPage(<ThreatsPage />);
    await screen.findByRole("button", { name: "Refresh now" });
    await browser.click(screen.getByRole("button", { name: "Refresh now" }));
    await screen.findByText(/Refresh throttled/);
    expect(screen.queryByText("Refresh completed.")).not.toBeInTheDocument();
  });

  it("hides the refresh control from students", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/threats/status")) {
        return Promise.resolve(
          json({ provider_configured: false, mode: "sample", items_count: 1 }),
        );
      }
      if (url.includes("/threats/items")) {
        return Promise.resolve(json({ items: [sampleItem], total: 1, page: 1 }));
      }
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });
    renderPage(<ThreatsPage />);
    await screen.findByRole("heading", { name: "Threat intelligence monitor" });
    expect(screen.queryByRole("button", { name: "Refresh now" })).not.toBeInTheDocument();
  });
});