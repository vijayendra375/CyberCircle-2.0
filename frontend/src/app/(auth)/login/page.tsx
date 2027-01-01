"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState, type FormEvent } from "react";

import { useAuth } from "@/components/providers/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { ApiError, errorMessage } from "@/lib/api";
import { DEMO_ACCOUNTS, demoModeEnabled, safeNextPath } from "@/lib/demo";
import { useI18n } from "@/lib/i18n";

function LoginForm() {
  const { t } = useI18n();
  const { user, loading, login } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));
  const justDeleted = searchParams.get("deleted") === "1";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!loading && user) {
      router.replace(nextPath);
    }
  }, [loading, user, router, nextPath]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submittingRef.current) return;
    submittingRef.current = true;
    setFormError(null);
    setFieldErrors({});
    setSubmitting(true);
    try {
      await login({ email: email.trim(), password });
      router.replace(nextPath);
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

  return (
    <Card>
      <div className="mb-5">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          {t("auth.login.title")}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{t("auth.login.subtitle")}</p>
      </div>

      {justDeleted ? (
        <Alert tone="success" className="mb-4">
          {t("auth.deletedBanner")}
        </Alert>
      ) : null}

      {formError ? (
        <Alert tone="error" className="mb-4">
          {formError}
        </Alert>
      ) : null}

      <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4" noValidate>
        <Input
          label={t("auth.email")}
          name="email"
          type="email"
          autoComplete="username"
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
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={fieldErrors.password ?? null}
        />
        <Button type="submit" className="w-full" loading={submitting} disabled={submitting}>
          {submitting ? t("auth.login.submitting") : t("auth.login.submit")}
        </Button>
      </form>

      <p className="mt-4 text-center text-sm">
        <Link href="/forgot-password" className="font-semibold text-brand-700 hover:underline">
          Forgot your password?
        </Link>
      </p>

      <p className="mt-4 text-center text-sm text-slate-600">
        {t("auth.noAccount")}{" "}
        <Link href="/register" className="font-semibold text-brand-700 hover:underline">
          {t("auth.goRegister")}
        </Link>
      </p>

      {/* Demo credentials only in explicit demo mode (H3 security). */}
      {demoModeEnabled() ? (
      <div className="mt-6 border-t border-slate-200 pt-4">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          {t("auth.demoTitle")}
        </h2>
        <ul className="mt-3 space-y-2">
          {DEMO_ACCOUNTS.map((account) => (
            <li
              key={account.email}
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2"
            >
              <div className="min-w-0">
                <p className="text-xs font-semibold text-slate-700">{t(account.roleKey)}</p>
                <p className="break-all text-xs text-slate-600">{account.email}</p>
                <p className="text-xs text-slate-500">{account.password}</p>
              </div>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => {
                  setEmail(account.email);
                  setPassword(account.password);
                  setFormError(null);
                  setFieldErrors({});
                }}
              >
                {t("auth.demoUse")}
              </Button>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-[11px] text-slate-500">{t("auth.demoNote")}</p>
      </div>
      ) : null}
    </Card>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="h-40" />}>
      <LoginForm />
    </Suspense>
  );
}
