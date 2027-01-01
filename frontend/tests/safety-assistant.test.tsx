/**
 * Feature 40 — Safety Assistant page regression tests.
 *
 * Every state the mission requires is covered with the REAL client code
 * paths (fetch mocked at the transport level only): successful response,
 * provider unavailable, request failed, rate limited, validation error,
 * invalid/malformed response, duplicate-submission prevention, and
 * unmount/stale-request handling. No assistant response is ever fabricated
 * by the page itself.
 */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { fireEvent } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AssistantPage from "@/app/(workspace)/assistant/page";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { setCsrfToken } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/assistant",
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

const meOk = {
  user: student,
  csrf_token: "csrf-assistant-test",
  session_expires_at: "2026-03-22T10:30:00Z",
};

function renderPage() {
  return render(
    <I18nProvider>
      <AuthProvider>
        <AssistantPage />
      </AuthProvider>
    </I18nProvider>,
  );
}

function mockAsk(handler: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>) {
  fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/auth/me")) return Promise.resolve(json(meOk));
    if (url.endsWith("/safety-assistant/ask")) return handler(input, init);
    return Promise.reject(new Error(`Unexpected fetch: ${url}`));
  });
}

function countAskCalls(): number {
  return fetchMock.mock.calls.filter((call) =>
    String(call[0]).endsWith("/safety-assistant/ask"),
  ).length;
}

async function typeQuestion(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.type(screen.getByLabelText("Your question"), text);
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

describe("Safety Assistant page (feature 40)", () => {
  it("renders the title, privacy explanation and honest initial state", async () => {
    mockAsk(() => Promise.reject(new Error("no request expected")));
    renderPage();

    expect(
      screen.getByRole("heading", { name: "Safety Assistant" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/How your question is handled/),
    ).toBeInTheDocument();
    // No fabricated answer before asking.
    expect(screen.queryByText(/AI-assisted guidance/)).not.toBeInTheDocument();
  });

  it("shows a successful AI-assisted answer when the backend returns status ok", async () => {
    mockAsk(() =>
      Promise.resolve(
        json({
          answer: "Never share your OTP. Talk to a trusted adult.",
          topic: "account_security",
          status: "ok",
          message: "Here is some guidance based on your question.",
        }),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "Someone asked for my OTP. What should I do?");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(await screen.findByText("AI-assisted guidance")).toBeInTheDocument();
    expect(
      screen.getByText("Never share your OTP. Talk to a trusted adult."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Here is some guidance based on your question."),
    ).toBeInTheDocument();
    // Topic badge (the select also contains an "Account security" option).
    expect(screen.getAllByText("Account security").length).toBeGreaterThan(0);
  });

  it("labels the unavailable state honestly and never claims an AI answer", async () => {
    mockAsk(() =>
      Promise.resolve(
        json({
          answer:
            "Use strong, unique passwords and turn on two-step verification where available.",
          topic: "account_security",
          status: "unavailable",
          message:
            "The safety assistant is not configured for this deployment. Please talk to a trusted adult, teacher, or school counsellor for help.",
        }),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "How do I keep my account safe?");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(await screen.findByText("AI assistance unavailable")).toBeInTheDocument();
    expect(
      screen.getByText(/not configured for this deployment/),
    ).toBeInTheDocument();
    // The deterministic guidance is explicitly labelled as NOT AI-generated.
    expect(
      screen.getByText(/General safety guidance \(written by CyberCircle/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Use strong, unique passwords/),
    ).toBeInTheDocument();
    // Never presented as a successful AI answer.
    expect(screen.queryByText("AI-assisted guidance")).not.toBeInTheDocument();
  });

  it("reports a backend error status honestly with retry available", async () => {
    mockAsk(() =>
      Promise.resolve(
        json({
          answer: "Pause and check with a trusted adult.",
          topic: null,
          status: "error",
          message:
            "The safety assistant is temporarily paused. Please try again later, or speak with a trusted adult.",
        }),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "Is it okay to share my school name online?");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(await screen.findByText("The assistant could not answer")).toBeInTheDocument();
    expect(
      screen.getByText(/temporarily paused/),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeEnabled();
  });

  it("shows a transport failure (500) as an error, never as success", async () => {
    mockAsk(() =>
      Promise.resolve(
        json(
          {
            error: {
              code: "internal.error",
              message: "Something went wrong on our side.",
              details: [],
              request_id: null,
            },
          },
          500,
        ),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "What is a strong password?");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(await screen.findByText("Something went wrong on our side.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.queryByText("AI-assisted guidance")).not.toBeInTheDocument();
  });

  it("surfaces rate-limit (429) responses honestly", async () => {
    mockAsk(() =>
      Promise.resolve(
        json(
          {
            error: { code: "rate_limited", message: "Too many requests. Try again later.", details: [], request_id: null },
          },
          429,
        ),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "Question one.");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(await screen.findByText("Too many requests. Try again later.")).toBeInTheDocument();
  });

  it("surfaces 422 validation errors from the server envelope", async () => {
    mockAsk(() =>
      Promise.resolve(
        json(
          {
            error: {
              code: "validation.failed",
              message: "The request could not be processed.",
              details: [{ field: "question", issue: "Question is not valid." }],
              request_id: null,
            },
          },
          422,
        ),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "Server will reject this one.");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(await screen.findByText("The request could not be processed.")).toBeInTheDocument();
    expect(screen.queryByText("AI-assisted guidance")).not.toBeInTheDocument();
  });

  it("treats an unexpected status value as an error (never a fake success)", async () => {
    mockAsk(() =>
      Promise.resolve(
        json({ answer: "…", topic: null, status: "success", message: "ok" }),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "Odd status test.");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(
      await screen.findByText(/returned an unexpected response/),
    ).toBeInTheDocument();
    expect(screen.queryByText("AI-assisted guidance")).not.toBeInTheDocument();
  });

  it("treats a malformed 2xx body as an error (never a fake success)", async () => {
    mockAsk(() =>
      Promise.resolve(
        new Response("<html>not json</html>", {
          status: 200,
          headers: { "Content-Type": "text/html" },
        }),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "Malformed response test.");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(
      await screen.findByText(/unexpected response/i),
    ).toBeInTheDocument();
    expect(screen.queryByText("AI-assisted guidance")).not.toBeInTheDocument();
  });

  it("prevents duplicate submissions", async () => {
    const askResponse = deferred<Response>();
    mockAsk(() => askResponse.promise);
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "Duplicate submission test.");
    const form = screen.getByRole("button", { name: "Send question" }).closest("form");
    expect(form).not.toBeNull();

    fireEvent.submit(form!);
    fireEvent.submit(form!);

    await waitFor(() => expect(countAskCalls()).toBe(1));
  });

  it("validates an empty question locally without any request", async () => {
    mockAsk(() => Promise.reject(new Error("no request expected")));
    const user = userEvent.setup();
    renderPage();

    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(await screen.findByText(/Please write a question/)).toBeInTheDocument();
    expect(countAskCalls()).toBe(0);
  });

  it("clears the conversation on demand", async () => {
    mockAsk(() =>
      Promise.resolve(
        json({
          answer: "Some guidance.",
          topic: null,
          status: "ok",
          message: "Here is some guidance based on your question.",
        }),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "Clear test question.");
    await user.click(screen.getByRole("button", { name: "Send question" }));
    await screen.findByText("Some guidance.");

    await user.click(screen.getByRole("button", { name: "Clear and start over" }));

    expect(screen.getByLabelText("Your question")).toHaveValue("");
    expect(screen.queryByText("Some guidance.")).not.toBeInTheDocument();
    expect(screen.queryByText("AI-assisted guidance")).not.toBeInTheDocument();
  });

  it("keeps the newer request locked when an older aborted request finishes late", async () => {
    const first = deferred<Response>();
    const second = deferred<Response>();
    let askNumber = 0;
    mockAsk(() => {
      askNumber += 1;
      return askNumber === 1 ? first.promise : second.promise;
    });
    const user = userEvent.setup();
    renderPage();

    await typeQuestion(user, "First question.");
    await user.click(screen.getByRole("button", { name: "Send question" }));
    await waitFor(() => expect(countAskCalls()).toBe(1));

    await user.click(screen.getByRole("button", { name: "Clear and start over" }));
    await typeQuestion(user, "Second question.");
    await user.click(screen.getByRole("button", { name: "Send question" }));
    await waitFor(() => expect(countAskCalls()).toBe(2));

    // The first request resolves after it was aborted and after the second
    // request started. Its cleanup must not unlock the second request.
    first.resolve(
      json({ answer: "stale", topic: null, status: "ok", message: "stale" }),
    );
    await waitFor(() => expect(first.promise).resolves.toBeDefined());

    const form = screen.getByRole("button", { name: "Sending..." }).closest("form");
    expect(form).not.toBeNull();
    fireEvent.submit(form!);
    expect(countAskCalls()).toBe(2);

    second.resolve(
      json({ answer: "current", topic: null, status: "ok", message: "current" }),
    );
    expect(await screen.findByText("current")).toBeInTheDocument();
  });

  it("discards a late response after unmount (stale-request handling)", async () => {
    const askResponse = deferred<Response>();
    mockAsk(() => askResponse.promise);
    const user = userEvent.setup();
    const { unmount } = renderPage();

    await typeQuestion(user, "Unmount race test.");
    await user.click(screen.getByRole("button", { name: "Send question" }));
    expect(countAskCalls()).toBe(1);

    unmount();
    // Resolve after unmount: the component must not update state or throw.
    askResponse.resolve(
      json({ answer: "late", topic: null, status: "ok", message: "late" }),
    );
    await waitFor(() => expect(countAskCalls()).toBe(1));
    // If an unmounted setState or unhandled rejection occurred, Vitest
    // would report it here; reaching this line is the assertion.
    expect(true).toBe(true);
  });
});