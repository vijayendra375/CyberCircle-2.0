/**
 * Regression tests for the hardening pass: handler-level double-submit
 * guards (ref-based, so they hold for same-tick re-submits such as Enter
 * held before the disabled state renders), moderation conflict recovery,
 * and quiz answer re-submission guards.
 */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { fireEvent } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import LoginPage from "@/app/(auth)/login/page";
import RegisterPage from "@/app/(auth)/register/page";
import ActivityPage from "@/app/(workspace)/activity/page";
import ModerationPage from "@/app/(workspace)/moderation/page";
import ProfilePage from "@/app/(workspace)/profile/page";
import QuizPage from "@/app/(workspace)/academy/quiz/page";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { setCsrfToken } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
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

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

const student = {
  id: 1,
  email: "student@demo.cybercircle.example",
  display_name: "Asha",
  role: "student",
  preferred_language: "en",
  created_at: "2026-03-15T10:30:00Z",
};

const moderator = { ...student, id: 2, role: "moderator" };

const meOk = (user: typeof student) => ({
  user,
  csrf_token: "csrf-hardening",
  session_expires_at: "2026-03-22T10:30:00Z",
});

function meUnauthorized(): Response {
  return json(
    { error: { code: "auth.required", message: "Sign in to continue.", details: [], request_id: null } },
    401,
  );
}

function renderPage(page: React.ReactElement) {
  return render(
    <I18nProvider>
      <AuthProvider>
        {page}
      </AuthProvider>
    </I18nProvider>,
  );
}

function countCalls(urlFragment: string, method?: string): number {
  return fetchMock.mock.calls.filter((call) => {
    const url = String(call[0]);
    if (!url.includes(urlFragment)) return false;
    if (!method) return true;
    return ((call[1] as RequestInit | undefined)?.method ?? "GET").toUpperCase() === method;
  }).length;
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

describe("Login double-submit guard", () => {
  it("sends exactly one /auth/login request when the form submits twice before re-render", async () => {
    const loginResponse = deferred<Response>();
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(meUnauthorized());
      if (url.endsWith("/auth/login")) return loginResponse.promise;
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const user = userEvent.setup();
    renderPage(<LoginPage />);
    await screen.findByRole("heading", { name: "Welcome back" });
    await user.type(screen.getByLabelText("Email"), "student@demo.cybercircle.example");
    await user.type(screen.getByLabelText("Password"), "DemoStudent!2026");

    const form = screen.getByRole("button", { name: "Sign in" }).closest("form");
    expect(form).not.toBeNull();

    // Two synchronous submits (e.g. Enter held before the disabled state
    // renders) must not fire two auth requests.
    fireEvent.submit(form!);
    fireEvent.submit(form!);

    await waitFor(() => expect(countCalls("/auth/login", "POST")).toBe(1));
  });
});

describe("Register double-submit guard", () => {
  it("sends exactly one /auth/register request when the form submits twice", async () => {
    const registerResponse = deferred<Response>();
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(meUnauthorized());
      if (url.endsWith("/auth/register")) return registerResponse.promise;
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    const user = userEvent.setup();
    renderPage(<RegisterPage />);
    await screen.findByRole("heading", { name: "Create your account" });
    await user.type(screen.getByLabelText("Display name"), "Test User");
    await user.type(screen.getByLabelText("Email"), "new.user@demo.cybercircle.example");
    await user.type(screen.getByLabelText("Password"), "NewUser!2026");

    const form = screen.getByRole("button", { name: "Create account" }).closest("form");
    expect(form).not.toBeNull();

    fireEvent.submit(form!);
    fireEvent.submit(form!);

    await waitFor(() => expect(countCalls("/auth/register", "POST")).toBe(1));
  });
});

describe("Profile save double-submit guard", () => {
  it("sends exactly one PATCH when the save form submits twice", async () => {
    const patchResponse = deferred<Response>();
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.endsWith("/profile") && method === "GET") {
        return Promise.resolve(
          json({
            user: student,
            privacy: {
              ai_explanations_enabled: true,
              community_sharing: false,
              retention_months: 12,
              updated_at: "2026-03-15T10:30:00Z",
            },
            learning: { completed: 0, in_progress: 0, total: 7, percent: 0, quiz_accuracy: null },
          }),
        );
      }
      if (url.endsWith("/profile") && method === "PATCH") return patchResponse.promise;
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    const user = userEvent.setup();
    renderPage(<ProfilePage />);
    await screen.findByRole("heading", { name: "Personal safety profile" });

    const nameInput = screen.getByLabelText("Display name");
    await user.clear(nameInput);
    await user.type(nameInput, "Asha Rao");

    const form = screen.getByRole("button", { name: "Save changes" }).closest("form");
    expect(form).not.toBeNull();

    fireEvent.submit(form!);
    fireEvent.submit(form!);

    await waitFor(() => expect(countCalls("/profile", "PATCH")).toBe(1));
  });
});

describe("Activity load-more double-submit guard", () => {
  it("fires only one cursor request when Load more is clicked twice", async () => {
    const cursorResponse = deferred<Response>();
    const activityItem = (id: number) => ({
      id,
      kind: "message",
      status: "completed",
      risk_level: "medium",
      risk_score: 26,
      confidence: 0.42,
      ai_status: "not_requested",
      excerpt: `Synthetic scan excerpt ${id}`,
      created_at: "2026-03-15T10:30:00Z",
    });
    fetchMock.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("cursor=cursor-page-2")) return cursorResponse.promise;
      if (url.endsWith("/activity?limit=10")) {
        return Promise.resolve(
          json({ items: [activityItem(6), activityItem(5)], next_cursor: "cursor-page-2" }),
        );
      }
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    renderPage(<ActivityPage />);
    await screen.findByRole("heading", { name: "Activity timeline" });
    await screen.findByRole("button", { name: "Load more" });

    // Two synchronous clicks (before the disabled state renders) must not
    // issue two cursor requests.
    const loadMore = screen.getByRole("button", { name: "Load more" });
    fireEvent.click(loadMore);
    fireEvent.click(loadMore);

    await waitFor(() =>
      expect(countCalls("cursor=cursor-page-2", "GET")).toBe(1),
    );
  });
});

describe("Moderation decision conflict (409)", () => {
  it("closes the dialog, shows the conflict message and refetches the queue", async () => {
    const queueItem = {
      id: 901,
      alias: "student-demo-01",
      category: "impersonation",
      content_redacted: "Redacted test content.",
      submitted_at: "2026-12-20T07:16:00Z",
      cluster_label: "synthetic-cluster",
      cluster_size: 2,
    };
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(moderator)));
      if (url.includes("/community/moderation/queue")) {
        return Promise.resolve(json({ items: [queueItem], total: 1, page: 1 }));
      }
      if (url.includes("/community/moderation/901/decision") && method === "POST") {
        return Promise.resolve(
          json(
            { error: { code: "conflict", message: "Already decided.", details: [], request_id: null } },
            409,
          ),
        );
      }
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    const user = userEvent.setup();
    renderPage(<ModerationPage />);
    await screen.findByRole("button", { name: "Review" });
    await user.click(screen.getByRole("button", { name: "Review" }));
    await user.click(screen.getByRole("button", { name: "Approve and publish" }));
    await user.click(screen.getByRole("button", { name: "Confirm" }));

    // Honest conflict: message shown, dialog closed, queue refetched.
    await screen.findByText(/This report was already decided/);
    await waitFor(() => expect(countCalls("/community/moderation/queue")).toBe(2));
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Confirm" })).not.toBeInTheDocument(),
    );
    // No simulated success anywhere.
    expect(screen.queryByText(/Approved — a verified alert was published\./)).not.toBeInTheDocument();
  });
});

describe("Quiz answer double-submit guard", () => {
  it("sends exactly one answer request when the submit button fires twice", async () => {
    const answerResponse = deferred<Response>();
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk(student)));
      if (url.includes("/academy/quiz/answer") && method === "POST") return answerResponse.promise;
      if (url.includes("/academy/quiz") && method === "GET") {
        return Promise.resolve(
          json({
            questions: [
              {
                id: 11,
                topic: "otp_safety",
                difficulty: 1,
                prompt: "Who should never be asked for an OTP?",
                options: ["Nobody", "Anyone who calls you", "Your bank app"],
              },
            ],
            adaptive: false,
            selection: null,
          }),
        );
      }
      return Promise.reject(new Error(`Unexpected fetch: ${method} ${url}`));
    });

    const user = userEvent.setup();
    renderPage(<QuizPage />);
    await screen.findByRole("heading", { name: "Practice quiz" });
    await user.click(screen.getByRole("radio", { name: /Anyone who calls you/i }));

    const submitButton = screen.getByRole("button", { name: "Check answer" });
    fireEvent.click(submitButton);
    fireEvent.click(submitButton);

    await waitFor(() => expect(countCalls("/academy/quiz/answer", "POST")).toBe(1));
  });
});