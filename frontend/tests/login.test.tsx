import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import LoginPage from "@/app/(auth)/login/page";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { getCsrfToken, setCsrfToken } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";

const { replaceMock } = vi.hoisted(() => ({ replaceMock: vi.fn() }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/login",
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

const meUnauthorized = () =>
  json(
    {
      error: {
        code: "auth.required",
        message: "Sign in to continue.",
        details: [],
        request_id: "req-me",
      },
    },
    401,
  );

const authOk = {
  user: {
    id: 1,
    email: "student@demo.cybercircle.example",
    display_name: "Asha",
    role: "student",
    preferred_language: "en",
    created_at: "2026-03-15T10:30:00Z",
  },
  csrf_token: "csrf-login-1",
  session_expires_at: "2026-03-22T10:30:00Z",
};

function renderLogin() {
  return render(
    <I18nProvider>
      <AuthProvider>
        <LoginPage />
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
  delete process.env.NEXT_PUBLIC_DEMO_MODE;
});

describe("Login page", () => {
  it("shows the server error for wrong credentials and does not navigate", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(meUnauthorized());
      if (url.endsWith("/auth/login")) {
        return Promise.resolve(
          json(
            {
              error: {
                code: "auth.invalid_credentials",
                message: "Incorrect email or password.",
                details: [],
                request_id: "req-login",
              },
            },
            401,
          ),
        );
      }
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const user = userEvent.setup();
    renderLogin();

    await screen.findByRole("heading", { name: "Welcome back" });
    await user.type(screen.getByLabelText("Email"), "student@demo.cybercircle.example");
    await user.type(screen.getByLabelText("Password"), "WrongPassword!2026");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Incorrect email or password.");
    expect(replaceMock).not.toHaveBeenCalled();
    expect(getCsrfToken()).toBeNull();

    const loginCall = fetchMock.mock.calls.find((call) =>
      String(call[0]).endsWith("/auth/login"),
    );
    expect(loginCall).toBeDefined();
    const init = loginCall?.[1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(JSON.parse(String(init.body))).toEqual({
      email: "student@demo.cybercircle.example",
      password: "WrongPassword!2026",
    });
  });

  it("stores the CSRF token in memory after a successful sign-in and routes home", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(meUnauthorized());
      if (url.endsWith("/auth/login")) return Promise.resolve(json(authOk));
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const user = userEvent.setup();
    renderLogin();

    await screen.findByRole("heading", { name: "Welcome back" });
    await user.type(screen.getByLabelText("Email"), "student@demo.cybercircle.example");
    await user.type(screen.getByLabelText("Password"), "DemoStudent!2026");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/"));
    expect(getCsrfToken()).toBe("csrf-login-1");
    // The CSRF token must never be persisted in browser storage.
    expect(JSON.stringify(window.localStorage)).not.toContain("csrf-login-1");
  });

  it("fills the form from a demo account card when demo mode is enabled", async () => {
    process.env.NEXT_PUBLIC_DEMO_MODE = "true";
    fetchMock.mockResolvedValue(meUnauthorized());
    const user = userEvent.setup();
    renderLogin();

    await screen.findByRole("heading", { name: "Welcome back" });
    const useButtons = screen.getAllByRole("button", { name: "Use" });
    expect(useButtons).toHaveLength(3);
    await user.click(useButtons[0]!);

    expect(screen.getByLabelText("Email")).toHaveValue("student@demo.cybercircle.example");
    expect(screen.getByLabelText("Password")).toHaveValue("DemoStudent!2026");
  });

  it("hides demo credentials when NEXT_PUBLIC_DEMO_MODE is not true (H3)", async () => {
    delete process.env.NEXT_PUBLIC_DEMO_MODE;
    fetchMock.mockResolvedValue(meUnauthorized());
    renderLogin();

    await screen.findByRole("heading", { name: "Welcome back" });
    expect(screen.queryByRole("button", { name: "Use" })).toBeNull();
    expect(screen.queryByText("student@demo.cybercircle.example")).toBeNull();
  });
});
