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

export default function VerifyEmailPage() {
  const { t } = useI18n();
  const { user, loading, verifyEmail, resendVerification } = useAuth();
  const router = useRouter();
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [resending, setResending] = useState(false);
  const [resendMessage, setResendMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && user) router.replace("/");
  }, [loading, user, router]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submittingRef.current) return;
    submittingRef.current = true;
    setFormError(null);
    setSubmitting(true);
    try {
      await verifyEmail(token.trim());
      router.replace("/");
    } catch (error) {
      setFormError(
        error instanceof ApiError && error.status === 401
          ? t("auth.verification.invalid")
          : errorMessage(error),
      );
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
      <div className="mb-5">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          {t("auth.verification.title")}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{t("auth.verification.subtitle")}</p>
      </div>
      {formError ? (
        <Alert tone="error" className="mb-4">
          {formError}
        </Alert>
      ) : null}
      <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4" noValidate>
        <Input
          label={t("auth.verification.tokenLabel")}
          name="token"
          autoComplete="one-time-code"
          required
          maxLength={128}
          value={token}
          onChange={(event) => setToken(event.target.value)}
          hint={t("auth.verification.tokenHint")}
        />
        <Button type="submit" className="w-full" loading={submitting} disabled={submitting}>
          {submitting ? t("auth.verification.submitting") : t("auth.verification.submit")}
        </Button>
      </form>
      <div className="mt-6 border-t border-slate-200 pt-5">
        <h2 className="text-sm font-semibold text-slate-900">
          {t("auth.verification.resendTitle")}
        </h2>
        <div className="mt-3 space-y-3">
          <Input
            label={t("auth.email")}
            name="resend_email"
            type="email"
            autoComplete="email"
            inputMode="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <Button
            type="button"
            variant="secondary"
            className="w-full"
            loading={resending}
            disabled={resending || !email.trim()}
            onClick={() => void handleResend()}
          >
            {resending ? t("auth.verification.resending") : t("auth.verification.resend")}
          </Button>
          {resendMessage ? <Alert tone="info">{resendMessage}</Alert> : null}
        </div>
      </div>
      <p className="mt-4 text-center text-sm text-slate-600">
        <Link href="/register" className="font-semibold text-brand-700 hover:underline">
          {t("auth.verification.back")}
        </Link>
      </p>
    </Card>
  );
}
