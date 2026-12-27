"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { completePasswordReset } from "@/lib/password-reset-api";

export default function ResetPasswordPage() {
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [completed, setCompleted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    if (password !== confirmation) {
      setError("The passwords do not match.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await completePasswordReset(token, password);
      setCompleted(true);
      setToken("");
      setPassword("");
      setConfirmation("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to reset the password.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <h1 className="text-2xl font-bold tracking-tight text-slate-900">Choose a new password</h1>
      <p className="mt-2 text-sm text-slate-600">
        Enter the one-time token from your reset email and choose a new password. For safety, the token
        is entered here rather than placed in a URL.
      </p>
      {completed ? (
        <Alert tone="success" className="mt-5">
          Your password has been updated and existing sessions have been revoked. Sign in with your new password.
        </Alert>
      ) : (
        <form onSubmit={(event) => void submit(event)} className="mt-5 space-y-4">
          {error ? <Alert tone="error">{error}</Alert> : null}
          <Input
            label="One-time reset token"
            name="token"
            type="text"
            autoComplete="off"
            required
            maxLength={128}
            value={token}
            onChange={(event) => setToken(event.target.value)}
          />
          <Input
            label="New password"
            name="password"
            type="password"
            autoComplete="new-password"
            required
            maxLength={128}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            hint="Use a unique password that you do not use on other sites."
          />
          <Input
            label="Confirm new password"
            name="confirm-password"
            type="password"
            autoComplete="new-password"
            required
            maxLength={128}
            value={confirmation}
            onChange={(event) => setConfirmation(event.target.value)}
          />
          <Button type="submit" className="w-full" loading={busy} disabled={busy}>
            Update password
          </Button>
        </form>
      )}
      <p className="mt-5 text-center text-sm">
        <Link href="/login" className="font-semibold text-brand-700 hover:underline">Back to sign in</Link>
      </p>
    </Card>
  );
}
