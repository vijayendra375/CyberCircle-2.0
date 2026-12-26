import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import RegisterPage from "@/app/(auth)/register/page";
import VerifyEmailPage from "@/app/(auth)/verify-email/page";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { getCsrfToken, setCsrfToken } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";

const { replaceMock } = vi.hoisted(() => ({ replaceMock: vi.fn() }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn(), refresh: vi.fn() }),
}));

const fetchMock = vi.fn();

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const unauthenticated = () =>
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
    id: 9,
    email: "student@example.org",
    display_name: "Student",
    role: "student",
    preferred_language: "en",
    is_verified: true,
    created_at: "2026-12-25T00:00:00Z",
  },
  csrf_token: "csrf-verified",
  session_expires_at: "2027-01-01T00:00:00Z",
};

function renderWithAuth(page: ReactNode) {
  return render(
    <I18nProvider>
      <AuthProvider>{page}</AuthProvider>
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

describe("Email verification flow", () => {
  it("keeps registration pending and does not navigate as an authenticated user", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(unauthenticated());
      if (url.endsWith("/auth/register")) {
        return Promise.resolve(
          json({
            email: "student@example.org",
            is_verified: false,
            delivery_status: "unavailable",
            message: "Email delivery is not configured yet.",
          }, 201),
        );
      }
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const user = userEvent.setup();
    renderWithAuth(<RegisterPage />);

    await screen.findByRole("heading", { name: "Create your account" });
    await user.type(screen.getByLabelText("Display name"), "Student");
    await user.type(screen.getByLabelText("Email"), "student@example.org");
    await user.type(screen.getByLabelText("Password"), "StudentPass!2026");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("heading", { name: "Check your email" })).toBeTruthy();
    expect(screen.getByText(/Email delivery is not configured yet/i)).toBeTruthy();
    expect(replaceMock).not.toHaveBeenCalledWith("/");
    expect(getCsrfToken()).toBeNull();
    expect(screen.getByRole("link", { name: "Enter verification code" })).toHaveAttribute(
      "href",
      "/verify-email",
    );
  });

  it("sends a resend request without creating an authenticated session", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(unauthenticated());
      if (url.endsWith("/auth/register")) {
        return Promise.resolve(json({
          email: "student@example.org",
          is_verified: false,
          delivery_status: "unavailable",
          message: "Delivery unavailable.",
        }, 201));
      }
      if (url.endsWith("/auth/resend-verification")) {
        return Promise.resolve(json({
          email: "student@example.org",
          is_verified: false,
          delivery_status: "unknown",
          message: "If an unverified account exists, a message may be sent.",
        }, 202));
      }
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const user = userEvent.setup();
    renderWithAuth(<RegisterPage />);
    await screen.findByRole("heading", { name: "Create your account" });
    await user.type(screen.getByLabelText("Display name"), "Student");
    await user.type(screen.getByLabelText("Email"), "student@example.org");
    await user.type(screen.getByLabelText("Password"), "StudentPass!2026");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    await screen.findByRole("heading", { name: "Check your email" });
    await user.click(screen.getByRole("button", { name: "Resend verification email" }));

    expect(await screen.findByText(/If an unverified account exists/i)).toBeTruthy();
    expect(getCsrfToken()).toBeNull();
    expect(replaceMock).not.toHaveBeenCalledWith("/");
  });

  it("applies a session only after the verification endpoint succeeds", async () => {
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(unauthenticated());
      if (url.endsWith("/auth/verify-email")) return Promise.resolve(json(authOk));
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const user = userEvent.setup();
    renderWithAuth(<VerifyEmailPage />);
    await screen.findByRole("heading", { name: "Verify your email" });
    await user.type(screen.getByLabelText("Verification code"), "valid-one-time-token");
    await user.click(screen.getByRole("button", { name: "Verify email and continue" }));

    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/"));
    expect(getCsrfToken()).toBe("csrf-verified");
  });
});
