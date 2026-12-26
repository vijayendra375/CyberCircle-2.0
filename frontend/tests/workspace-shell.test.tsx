/**
 * CC-004 regression: navigation status labels.
 *
 * Community, Threats and Moderation are implemented and live (Phase 5,
 * verified against the real backend by the E2E suite), so their nav links
 * must NOT carry a "Soon" badge. Role gating is preserved: students never
 * see the Moderation link (the API remains the real authority).
 */
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { WorkspaceShell } from "@/components/layout/WorkspaceShell";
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

const student = {
  id: 1,
  email: "student@demo.cybercircle.example",
  display_name: "Asha",
  role: "student",
  preferred_language: "en",
  created_at: "2026-03-15T10:30:00Z",
};

const moderator = { ...student, id: 2, role: "moderator" };

function renderShell() {
  return render(
    <I18nProvider>
      <AuthProvider>
        <WorkspaceShell>
          <div>page content</div>
        </WorkspaceShell>
      </AuthProvider>
    </I18nProvider>,
  );
}

function mockMe(user: typeof student) {
  fetchMock.mockImplementation((input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/auth/me")) {
      return Promise.resolve(
        json({ user, csrf_token: "csrf-shell", session_expires_at: "2026-03-22T10:30:00Z" }),
      );
    }
    return Promise.reject(new Error(`Unexpected fetch: ${url}`));
  });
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

describe("WorkspaceShell navigation status (CC-004)", () => {
  it("shows no 'Soon' badge for any live module", async () => {
    mockMe(moderator);
    renderShell();

    await screen.findByRole("navigation", { name: "Primary navigation" });
    // The stale badge text must be absent anywhere in the shell.
    expect(screen.queryByText("Soon")).toBeNull();
  });

  it("links every implemented module by its exact name", async () => {
    mockMe(moderator);
    renderShell();

    await screen.findByRole("navigation", { name: "Primary navigation" });
    for (const name of [
      "Dashboard",
      "Activity",
      "Search",
      "Scan Message",
      "Scan URL",
      "Compare",
      "Cyber Academy",
      "Safety Assistant",
      "Community",
      "Threats",
      "Moderation",
      "Profile",
      "Privacy Centre",
    ]) {
      expect(
        screen.getAllByRole("link", { name }).length,
        `expected a nav link named "${name}"`,
      ).toBeGreaterThan(0);
    }
  });

  it("keeps role gating: students do not see the Moderation link", async () => {
    mockMe(student);
    renderShell();

    await screen.findByRole("navigation", { name: "Primary navigation" });
    // Desktop sidebar and mobile drawer both render SidebarContent; the
    // moderation link must be absent from every copy.
    expect(screen.queryAllByRole("link", { name: "Moderation" })).toHaveLength(0);
    // Live community modules remain visible to students.
    expect(screen.getAllByRole("link", { name: "Community" }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: "Threats" }).length).toBeGreaterThan(0);
  });
});