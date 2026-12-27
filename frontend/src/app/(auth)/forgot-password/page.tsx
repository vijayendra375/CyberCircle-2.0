"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { requestPasswordReset } from "@/lib/password-reset-api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await requestPasswordReset(email);
      setSubmitted(true);
    } catch {
      setError("We could not process that request. Please wait a moment and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <h1 className="text-2xl font-bold tracking-tight text-slate-900">Reset your password</h1>
      <p className="mt-2 text-sm text-slate-600">
        Enter the email address on your account. If it is eligible, reset instructions will be sent.
      </p>
      {submitted ? (
        <Alert tone="success" className="mt-5">
          If an eligible account exists for that address, password reset instructions will be sent.
          Check your inbox and spam folder. The response is the same whether or not an account exists.
        </Alert>
      ) : (
        <form onSubmit={(event) => void submit(event)} className="mt-5 space-y-4">
          {error ? <Alert tone="error">{error}</Alert> : null}
          <Input
            label="Email address"
            name="email"
            type="email"
            autoComplete="email"
            inputMode="email"
            required
            maxLength={254}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <Button type="submit" className="w-full" loading={busy} disabled={busy}>
            Send reset instructions
          </Button>
        </form>
      )}
      <p className="mt-5 text-center text-sm">
        <Link href="/login" className="font-semibold text-brand-700 hover:underline">Back to sign in</Link>
      </p>
    </Card>
  );
}
