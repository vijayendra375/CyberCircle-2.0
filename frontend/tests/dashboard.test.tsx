import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import DashboardPage from "@/app/(workspace)/page";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { setCsrfToken } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/",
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

const meOk = {
  user: {
    id: 1,
    email: "student@demo.cybercircle.example",
    display_name: "Asha",
    role: "student",
    preferred_language: "en",
    created_at: "2026-03-15T10:30:00Z",
  },
  csrf_token: "csrf-dashboard",
  session_expires_at: "2026-03-22T10:30:00Z",
};

const summary = {
  scans_7d: 5,
  scans_30d: 6,
  avg_risk_score: 46,
  recent_scans: [
    {
      id: 6,
      kind: "url",
      risk_level: "critical",
      risk_score: 85,
      excerpt: "https://аpple.com.verify-account.example/secure",
      created_at: "2026-03-15T10:30:00Z",
    },
    {
      id: 5,
      kind: "message",
      risk_level: "medium",
      risk_score: 26,
      excerpt: "Please confirm your account details today.",
      created_at: "2026-03-14T09:00:00Z",
    },
    {
      id: 2,
      kind: "message",
      risk_level: "medium",
      risk_score: 37,
      excerpt: "Your parcel could not be delivered.",
      created_at: "2026-03-12T08:00:00Z",
    },
    {
      id: 1,
      kind: "message",
      risk_level: "high",
      risk_score: 70,
      excerpt: "Your school account needs your password and OTP now.",
      created_at: "2026-03-11T07:00:00Z",
    },
    {
      id: 4,
      kind: "url",
      risk_level: "low",
      risk_score: 0,
      excerpt: "https://library.example.org/books/return-policy",
      created_at: "2026-03-09T06:00:00Z",
    },
  ],
  weekly_activity: [
    { date: "2026-03-09", count: 1 },
    { date: "2026-03-10", count: 0 },
    { date: "2026-03-11", count: 1 },
    { date: "2026-03-12", count: 1 },
    { date: "2026-03-13", count: 0 },
    { date: "2026-03-14", count: 1 },
    { date: "2026-03-15", count: 1 },
  ],
  risk_distribution: { low: 1, medium: 2, high: 2, critical: 1 },
  learning: { completed: 2, total: 7, percent: 29 },
  active_alerts: [
    {
      id: 2,
      title: "Fake scholarship payment requests",
      category: "scam",
      severity: "high",
      published_at: "2026-03-14T10:00:00Z",
    },
    {
      id: 1,
      title: "OTP phishing impersonating bank support",
      category: "phishing",
      severity: "high",
      published_at: "2026-03-13T10:00:00Z",
    },
  ],
};

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  setCsrfToken(null);
});

afterEach(() => {
  vi.unstubAllGlobals();
  setCsrfToken(null);
});

describe("Dashboard page", () => {
  it("renders seeded-style stats, recent scans, alerts and learning progress", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk));
      if (url.endsWith("/dashboard/summary")) return Promise.resolve(json(summary));
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const { container } = render(
      <I18nProvider>
        <AuthProvider>
          <DashboardPage />
        </AuthProvider>
      </I18nProvider>,
    );

    await screen.findByRole("heading", { name: "Your safety dashboard" });
    expect(screen.getByText("Hello, Asha")).toBeInTheDocument();

    await waitFor(() => {
      expect(container.querySelector('[data-stat="scans-7d"]')).toHaveTextContent("5");
    });
    expect(container.querySelector('[data-stat="scans-30d"]')).toHaveTextContent("6");
    expect(container.querySelector('[data-stat="avg-risk"]')).toHaveTextContent("46");

    // Recent scans link to their result pages; five are returned by the summary.
    const recent = container.querySelectorAll("[data-scan-id]");
    expect(recent).toHaveLength(5);
    expect(recent[0]).toHaveAttribute("href", "/scan/6");
    expect(recent[0]).toHaveTextContent("Critical");

    // Risk mix legend keeps exact counts.
    expect(container.querySelector('[data-risk-count="low"]')).toHaveTextContent("1");
    expect(container.querySelector('[data-risk-count="medium"]')).toHaveTextContent("2");
    expect(container.querySelector('[data-risk-count="high"]')).toHaveTextContent("2");
    expect(container.querySelector('[data-risk-count="critical"]')).toHaveTextContent("1");

    // Alerts and learning progress.
    expect(screen.getByText("Fake scholarship payment requests")).toBeInTheDocument();
    expect(screen.getByText("2 of 7 lessons completed")).toBeInTheDocument();

    // The dashboard summary request is authenticated via the session cookie only.
    const summaryCall = fetchMock.mock.calls.find((call) =>
      String(call[0]).endsWith("/dashboard/summary"),
    );
    expect((summaryCall?.[1] as RequestInit).credentials).toBe("include");
  });

  it("shows retry UI when the summary request fails", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk));
      if (url.endsWith("/dashboard/summary")) return Promise.reject(new TypeError("Failed to fetch"));
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    render(
      <I18nProvider>
        <AuthProvider>
          <DashboardPage />
        </AuthProvider>
      </I18nProvider>,
    );

    await screen.findByText("We could not load your dashboard.");
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
