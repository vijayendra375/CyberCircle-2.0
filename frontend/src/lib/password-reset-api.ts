/**
 * Password recovery requests. Tokens are entered manually from the email;
 * they are never placed in a URL, browser history, or referrer.
 */
import { apiBaseUrl } from "@/lib/api";

const GENERIC_FAILURE = "Unable to complete this request. Please try again.";
const REQUEST_TIMEOUT_MS = 20_000;

async function post(path: string, payload: Record<string, string>): Promise<{ message: string }> {
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl()}${path}`, {
      method: "POST",
      credentials: "include",
      cache: "no-store",
      referrerPolicy: "no-referrer",
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new Error(GENERIC_FAILURE);
  }
  if (!response.ok) {
    if (path.endsWith("/request")) {
      // The request endpoint intentionally has a generic accepted response;
      // don't reveal account existence through client-side error detail.
      throw new Error(GENERIC_FAILURE);
    }
    throw new Error("The reset token is invalid or expired, or the request could not be completed.");
  }
  const result: unknown = await response.json().catch(() => null);
  if (!result || typeof result !== "object" || !("message" in result) || typeof result.message !== "string") {
    throw new Error(GENERIC_FAILURE);
  }
  return { message: result.message };
}

export function requestPasswordReset(email: string): Promise<{ message: string }> {
  return post("/auth/password-reset/request", { email: email.trim() });
}

export function completePasswordReset(token: string, password: string): Promise<{ message: string }> {
  return post("/auth/password-reset/complete", { token: token.trim(), password });
}
