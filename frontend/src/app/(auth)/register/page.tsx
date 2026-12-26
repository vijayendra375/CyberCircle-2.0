"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { useAuth } from "@/components/providers/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { ApiError, errorMessage } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { VerificationPending } from "@/lib/types";

export default function RegisterPage() {
  const { t } = useI18n();
  const { user, loading, register, resendVerification } = useAuth();
  const router = useRouter();

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const [resending, setResending] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [pending, setPending] = useState<VerificationPending | null>(null);
  const [resendMessage, setResendMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && user) router.replace("/");
  }, [loading, user, router]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submittingRef.current) return;
    submittingRef.current = true;
    setFormError(null);
    setFieldErrors({});
    setSubmitting(true);
    try {
      const result = await register({
        display_name: displayName.trim(),
        email: email.trim(),
        password,
      });
      setPending(result);
    } catch (error) {
      if (error instanceof ApiError) {
        setFieldErrors(error.fieldErrors());
        setFormError(error.message);
      } else {
        setFormError(errorMessage(error));
      }
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  };

  const handleResend = async () => {
    setResending(true);
    setResendMessage(null);
    try {
      const result = await resendVerification(email.trim());
      setResendMessage(result.message);
    } catch (error) {
      setResendMessage(errorMessage(error));
    } finally {
      setResending(false);
    }
  };

  return (
    <Card>
      {pending ? (
        <>
          <div className="mb-5">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              {t("auth.verification.pendingTitle")}
            </h1>
            <p className="mt-1 break-all text-sm text-slate-600">{pending.email}</p>
          </div>
          <Alert
            tone={pending.delivery_status === "sent" ? "success" : pending.delivery_status === "unknown" ? "info" : "warning"}
            className="mb-4"
          >
            {pending.message}
          </Alert>
          <p className="mb-4 text-sm text-slate-700">
            {t("auth.verification.pendingHelp")}
          </p>
          <div className="space-y-3">
            <Link
              href="/verify-email"
              className="inline-flex w-full items-center justify-center rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-brand-700"
            >
              {t("auth.verification.enterCode")}
            </Link>
            <Button
              type="button"
              variant="secondary"
              className="w-full"
              onClick={() => void handleResend()}
              loading={resending}
              disabled={resending}
            >
              {resending ? t("auth.verification.resending") : t("auth.verification.resend")}
            </Button>
            {resendMessage ? <Alert tone="info">{resendMessage}</Alert> : null}
          </div>
          <p className="mt-4 text-center text-sm text-slate-600">
            <Link href="/login" className="font-semibold text-brand-700 hover:underline">
              {t("auth.goLogin")}
            </Link>
          </p>
        </>
      ) : (
        <>
          <div className="mb-5">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              {t("auth.register.title")}
            </h1>
            <p className="mt-1 text-sm text-slate-600">{t("auth.register.subtitle")}</p>
          </div>

          {formError ? (
            <Alert tone="error" className="mb-4">
              {formError}
            </Alert>
          ) : null}

          <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4" noValidate>
            <Input
              label={t("auth.displayName")}
              name="display_name"
              autoComplete="name"
              required
              maxLength={60}
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
              error={fieldErrors.display_name ?? null}
              placeholder="Asha"
            />
            <Input
              label={t("auth.email")}
              name="email"
              type="email"
              autoComplete="email"
              inputMode="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              error={fieldErrors.email ?? null}
              placeholder="you@example.org"
            />
            <Input
              label={t("auth.password")}
              name="password"
              type="password"
              autoComplete="new-password"
              required
              maxLength={128}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              error={fieldErrors.password ?? null}
              hint={t("auth.passwordHint")}
            />
            <Button type="submit" className="w-full" loading={submitting} disabled={submitting}>
              {submitting ? t("auth.register.submitting") : t("auth.register.submit")}
            </Button>
          </form>

          <p className="mt-4 text-center text-sm text-slate-600">
            {t("auth.haveAccount")}{" "}
            <Link href="/login" className="font-semibold text-brand-700 hover:underline">
              {t("auth.goLogin")}
            </Link>
          </p>
        </>
      )}
    </Card>
  );
}
