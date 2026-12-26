import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ActivityPage from "@/app/(workspace)/activity/page";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { setCsrfToken } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/activity",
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
  csrf_token: "csrf-activity",
  session_expires_at: "2026-03-22T10:30:00Z",
};

const item = (id: number, risk: string, score: number) => ({
  id,
  kind: "message",
  status: "completed",
  risk_level: risk,
  risk_score: score,
  confidence: 0.42,
  ai_status: "not_requested",
  excerpt: `Synthetic scan excerpt ${id}`,
  created_at: "2026-03-15T10:30:00Z",
});

const pageOne = {
  items: [item(6, "critical", 85), item(5, "medium", 26)],
  next_cursor: "cursor-page-2",
};

const pageTwo = {
  // Item 5 repeats on purpose: the client must de-duplicate by id.
  items: [item(5, "medium", 26), item(4, "low", 0)],
  next_cursor: null,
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

describe("Activity timeline page", () => {
  it("shows the first page, loads the next page with the cursor and de-duplicates items", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk));
      if (url.includes("/activity") && url.includes("cursor=cursor-page-2")) {
        return Promise.resolve(json(pageTwo));
      }
      if (url.endsWith("/activity?limit=10")) return Promise.resolve(json(pageOne));
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const user = userEvent.setup();
    const { container } = render(
      <I18nProvider>
        <AuthProvider>
          <ActivityPage />
        </AuthProvider>
      </I18nProvider>,
    );

    await screen.findByRole("heading", { name: "Activity timeline" });
    await waitFor(() => {
      expect(container.querySelectorAll("[data-activity-id]")).toHaveLength(2);
    });

    const first = container.querySelector('[data-activity-id="6"]');
    expect(first).toHaveAttribute("href", "/scan/6");
    expect(first).toHaveTextContent("Synthetic scan excerpt 6");
    expect(first).toHaveTextContent("Critical");
    expect(screen.getByTestId("activity-count")).toHaveTextContent("2 scans shown");
    expect(screen.getAllByText(/Confidence: 42%/)).toHaveLength(2);

    // Load more requests the next page using the opaque cursor.
    await user.click(screen.getByRole("button", { name: "Load more" }));

    await waitFor(() => {
      expect(container.querySelectorAll("[data-activity-id]")).toHaveLength(3);
    });
    const ids = Array.from(container.querySelectorAll("[data-activity-id]")).map((node) =>
      node.getAttribute("data-activity-id"),
    );
    expect(ids).toEqual(["6", "5", "4"]);
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(screen.getByText("You have reached the end of your activity.")).toBeInTheDocument();
    expect(screen.getByTestId("activity-count")).toHaveTextContent("3 scans shown");

    const cursorCall = fetchMock.mock.calls.find((call) =>
      String(call[0]).includes("cursor=cursor-page-2"),
    );
    expect(cursorCall).toBeDefined();
    expect(String(cursorCall?.[0])).toBe(
      "http://localhost:8000/api/v1/activity?limit=10&cursor=cursor-page-2",
    );
    expect((cursorCall?.[1] as RequestInit).credentials).toBe("include");
  });

  it("renders an empty state when the user has no scans", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk));
      if (url.includes("/activity")) return Promise.resolve(json({ items: [], next_cursor: null }));
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    render(
      <I18nProvider>
        <AuthProvider>
          <ActivityPage />
        </AuthProvider>
      </I18nProvider>,
    );

    await screen.findByText("No activity yet");
    expect(screen.getByText("Back to dashboard")).toBeInTheDocument();
  });
});
