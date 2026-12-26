import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import PrivacyPage from "@/app/(workspace)/privacy/page";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { getCsrfToken, setCsrfToken } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";

const { replaceMock } = vi.hoisted(() => ({ replaceMock: vi.fn() }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/privacy",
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
  csrf_token: "csrf-privacy-1",
  session_expires_at: "2026-03-22T10:30:00Z",
};

const overview = {
  settings: {
    ai_explanations_enabled: true,
    community_sharing: false,
    retention_months: 12,
    updated_at: "2026-03-15T10:30:00Z",
  },
  stored_scans: 6,
  stored_reports: 1,
  active_sessions: 1,
  retention_note: "Retention cleanup runs manually in this demonstration.",
};

const deleteResult = {
  deleted_scans: 6,
  deleted_reports: 1,
  revoked_sessions: 1,
  account_deleted: true,
};

function mockApi() {
  fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk));
    if (url.endsWith("/privacy") && method === "GET") return Promise.resolve(json(overview));
    if (url.endsWith("/privacy/delete") && method === "POST") {
      return Promise.resolve(json(deleteResult));
    }
    return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
  });
}

function renderPrivacy() {
  return render(
    <I18nProvider>
      <AuthProvider>
        <PrivacyPage />
      </AuthProvider>
    </I18nProvider>,
  );
}

beforeEach(() => {
  fetchMock.mockReset();
  replaceMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  setCsrfToken(null);
});

afterEach(() => {
  vi.unstubAllGlobals();
  setCsrfToken(null);
});

describe("Privacy Centre deletion flow", () => {
  it("shows stored counts and cancelling the modal deletes nothing", async () => {
    mockApi();
    const user = userEvent.setup();
    renderPrivacy();

    await screen.findByRole("heading", { name: "Privacy and Security Centre" });
    await screen.findByText("Your controls");
    expect(screen.getByText("Stored scans")).toBeInTheDocument();
    expect(screen.getByText("Community reports")).toBeInTheDocument();
    expect(getCsrfToken()).toBe("csrf-privacy-1");

    await user.click(screen.getByRole("button", { name: "Delete my account and data" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Delete your account and data?")).toBeInTheDocument();
    expect(within(dialog).getByText(/cannot be undone/i)).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Cancel, keep my data" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(replaceMock).not.toHaveBeenCalled();
    expect(
      fetchMock.mock.calls.some((call) => String(call[0]).endsWith("/privacy/delete")),
    ).toBe(false);
  });

  it("confirms full account deletion with CSRF, clears the session and redirects with a banner flag", async () => {
    mockApi();
    const user = userEvent.setup();
    renderPrivacy();

    await screen.findByRole("heading", { name: "Privacy and Security Centre" });
    await user.click(screen.getByRole("button", { name: "Delete my account and data" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Yes, delete everything" }));

    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/login?deleted=1"));
    const deleteCall = fetchMock.mock.calls.find((call) =>
      String(call[0]).endsWith("/privacy/delete"),
    );
    expect(deleteCall).toBeDefined();
    const init = deleteCall?.[1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-privacy-1");
    expect(JSON.parse(String(init.body))).toEqual({ confirm: true });

    // The in-memory token is cleared after the account is gone.
    expect(getCsrfToken()).toBeNull();
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});
