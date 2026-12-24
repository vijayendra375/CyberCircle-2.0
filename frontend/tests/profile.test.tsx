import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ProfilePage from "@/app/(workspace)/profile/page";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { getCsrfToken, setCsrfToken } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/profile",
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

const user = {
  id: 1,
  email: "student@demo.cybercircle.example",
  display_name: "Asha",
  role: "student",
  preferred_language: "en",
  created_at: "2026-03-15T10:30:00Z",
};

const meOk = {
  user,
  csrf_token: "csrf-profile-1",
  session_expires_at: "2026-03-22T10:30:00Z",
};

const privacy = {
  ai_explanations_enabled: true,
  community_sharing: false,
  retention_months: 12,
  updated_at: "2026-03-15T10:30:00Z",
};

const profileEn = {
  user,
  privacy,
  learning: { completed: 2, in_progress: 1, total: 7, percent: 29, quiz_accuracy: 66.7 },
};

const profileUpdated = {
  user: { ...user, display_name: "Asha Rao" },
  privacy,
  learning: { completed: 2, in_progress: 1, total: 7, percent: 29, quiz_accuracy: 66.7 },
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

describe("Profile page", () => {
  it("saves the display name with CSRF and confirms (English-only: no language control)", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk));
      if (url.endsWith("/profile") && method === "GET") return Promise.resolve(json(profileEn));
      if (url.endsWith("/profile") && method === "PATCH") return Promise.resolve(json(profileUpdated));
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    const browser = userEvent.setup();
    render(
      <I18nProvider>
        <AuthProvider>
          <ProfilePage />
        </AuthProvider>
      </I18nProvider>,
    );

    await screen.findByRole("heading", { name: "Personal safety profile" });
    expect(screen.getByText("66.7%")).toBeInTheDocument();
    expect(screen.getByText("student@demo.cybercircle.example")).toBeInTheDocument();

    const nameInput = screen.getByLabelText("Display name");
    expect(nameInput).toHaveValue("Asha");

    // D-024: the product is English-only — no language selection control.
    expect(screen.queryByLabelText("Preferred language")).not.toBeInTheDocument();

    // Nothing changed yet, so saving is disabled.
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();

    await browser.clear(nameInput);
    await browser.type(nameInput, "Asha Rao");
    const saveButton = screen.getByRole("button", { name: "Save changes" });
    expect(saveButton).toBeEnabled();
    await browser.click(saveButton);

    // The save confirmation appears while the page stays English.
    await screen.findByText("Profile saved.");
    expect(screen.getByRole("heading", { name: "Personal safety profile" })).toBeInTheDocument();
    expect(screen.getByLabelText("Display name")).toHaveValue("Asha Rao");

    const patchCall = fetchMock.mock.calls.find(
      (call) => (call[1] as RequestInit | undefined)?.method === "PATCH",
    );
    expect(patchCall).toBeDefined();
    const init = patchCall?.[1] as RequestInit;
    expect(String(patchCall?.[0])).toBe("http://localhost:8000/api/v1/profile");
    expect(init.credentials).toBe("include");
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-profile-1");
    // D-024: display name is the only field sent.
    expect(JSON.parse(String(init.body))).toEqual({ display_name: "Asha Rao" });
    expect(getCsrfToken()).toBe("csrf-profile-1");
  });

  it("shows field errors returned by the API envelope", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk));
      if (url.endsWith("/profile") && method === "GET") return Promise.resolve(json(profileEn));
      if (url.endsWith("/profile") && method === "PATCH") {
        return Promise.resolve(
          json(
            {
              error: {
                code: "validation.failed",
                message: "The request could not be processed.",
                details: [{ field: "display_name", issue: "Display name is required." }],
                request_id: "req-1",
              },
            },
            422,
          ),
        );
      }
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    const browser = userEvent.setup();
    render(
      <I18nProvider>
        <AuthProvider>
          <ProfilePage />
        </AuthProvider>
      </I18nProvider>,
    );

    await screen.findByRole("heading", { name: "Personal safety profile" });
    const nameInput = screen.getByLabelText("Display name");
    await browser.clear(nameInput);
    await browser.type(nameInput, "Temp Name");
    await browser.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(screen.getByText("Display name is required.")).toBeInTheDocument();
    });
    expect(screen.getByRole("heading", { name: "Personal safety profile" })).toBeInTheDocument();
  });
});