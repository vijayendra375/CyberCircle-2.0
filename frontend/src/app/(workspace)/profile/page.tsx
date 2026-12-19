"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/providers/AuthProvider";
import { useRoleLabel } from "@/components/ui/Badges";
import { Alert } from "@/components/ui/Alert";
import { Button, buttonClasses } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { PageLoading } from "@/components/ui/Feedback";
import { Input, Select } from "@/components/ui/Input";
import { ApiError, api, errorMessage } from "@/lib/api";
import { formatAccuracy, formatDate } from "@/lib/format";
import { useI18n } from "@/lib/i18n";
import type { Language, Profile } from "@/lib/types";

function LearningProgress({ profile }: { profile: Profile }) {
  const { t } = useI18n();
  const { learning } = profile;
  const percent = Math.min(100, Math.max(0, learning.percent));
  return (
    <Card>
      <CardHeader title={t("profile.learningTitle")} subtitle={t("profile.learningNote")} />
      <div className="flex items-baseline justify-between gap-2">
        <p className="text-sm font-medium text-slate-700">{t("profile.learningPercent")}</p>
        <p className="text-sm font-semibold text-brand-700">{learning.percent}%</p>
      </div>
      <div
        className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-slate-100"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={learning.percent}
        aria-label={t("profile.learningPercent")}
      >
        <div className="h-full rounded-full bg-brand-600" style={{ width: `${percent}%` }} />
      </div>
      <dl className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl bg-slate-50 p-3">
          <dt className="text-xs text-slate-500">{t("profile.learningCompleted")}</dt>
          <dd className="mt-1 text-xl font-bold text-slate-900">{learning.completed}</dd>
        </div>
        <div className="rounded-xl bg-slate-50 p-3">
          <dt className="text-xs text-slate-500">{t("profile.learningInProgress")}</dt>
          <dd className="mt-1 text-xl font-bold text-slate-900">{learning.in_progress}</dd>
        </div>
        <div className="rounded-xl bg-slate-50 p-3">
          <dt className="text-xs text-slate-500">{t("profile.learningTotal")}</dt>
          <dd className="mt-1 text-xl font-bold text-slate-900">{learning.total}</dd>
        </div>
        <div className="rounded-xl bg-slate-50 p-3">
          <dt className="text-xs text-slate-500">{t("profile.quizAccuracy")}</dt>
          <dd className="mt-1 text-xl font-bold text-slate-900">
            {learning.quiz_accuracy === null ? (
              <span className="text-sm font-medium text-slate-500">
                {t("profile.quizNoAttempts")}
              </span>
            ) : (
              formatAccuracy(learning.quiz_accuracy)
            )}
          </dd>
        </div>
      </dl>
    </Card>
  );
}

function ProfileForm({
  profile,
  onUpdated,
}: {
  profile: Profile;
  onUpdated: (profile: Profile) => void;
}) {
  const { t } = useI18n();
  const { updateUser } = useAuth();
  const [displayName, setDisplayName] = useState(profile.user.display_name);
  const [language, setLanguage] = useState<Language>(profile.user.preferred_language);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const dirty =
    displayName.trim() !== profile.user.display_name ||
    language !== profile.user.preferred_language;

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setSaved(false);
    setFormError(null);
    setFieldErrors({});
    try {
      const updated = await api.profile.update({
        display_name: displayName.trim(),
        preferred_language: language,
      });
      onUpdated(updated);
      updateUser(updated.user);
      setDisplayName(updated.user.display_name);
      setLanguage(updated.user.preferred_language);
      setSaved(true);
    } catch (error) {
      if (error instanceof ApiError) {
        setFieldErrors(error.fieldErrors());
        setFormError(error.message);
      } else {
        setFormError(errorMessage(error));
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card>
      <CardHeader title={t("profile.editTitle")} />
      {saved ? (
        <Alert tone="success" className="mb-4">
          {t("profile.saved")}
        </Alert>
      ) : null}
      {formError ? (
        <Alert tone="error" className="mb-4">
          {formError}
        </Alert>
      ) : null}
      <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4" noValidate>
        <Input
          label={t("profile.displayName")}
          name="display_name"
          autoComplete="name"
          required
          maxLength={60}
          value={displayName}
          onChange={(event) => {
            setDisplayName(event.target.value);
            setSaved(false);
          }}
          error={fieldErrors.display_name ?? null}
        />
        <Select
          label={t("profile.language")}
          name="preferred_language"
          value={language}
          onChange={(event) => {
            setLanguage(event.target.value as Language);
            setSaved(false);
          }}
          hint={t("profile.languageHint")}
          error={fieldErrors.preferred_language ?? null}
        >
          <option value="en">{t("search.language.en")}</option>
          <option value="hi">{t("search.language.hi")}</option>
        </Select>
        <div className="flex items-center gap-3">
          <Button type="submit" loading={saving} disabled={saving || !dirty}>
            {saving ? t("common.saving") : t("common.save")}
          </Button>
        </div>
      </form>
    </Card>
  );
}

export default function ProfilePage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const roleLabel = useRoleLabel();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    api.profile
      .get(controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setProfile(response);
        setStatus("ready");
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        if (controller.signal.aborted) return;
        setStatus("error");
      });
    return () => controller.abort();
  }, [user, reloadKey]);

  if (status === "loading") return <PageLoading label={t("profile.loading")} />;

  if (status === "error" || !profile) {
    return (
      <Card className="mx-auto max-w-lg text-center">
        <h1 className="text-lg font-semibold text-slate-900">{t("common.errorTitle")}</h1>
        <p className="mt-2 text-sm text-slate-600">{t("profile.loadError")}</p>
        <Button
          variant="primary"
          size="sm"
          className="mt-4"
          onClick={() => {
            setStatus("loading");
            setReloadKey((key) => key + 1);
          }}
        >
          {t("common.retry")}
        </Button>
      </Card>
    );
  }

  const privacy = profile.privacy;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
          {t("profile.title")}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{t("profile.subtitle")}</p>
      </header>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <ProfileForm profile={profile} onUpdated={setProfile} />
          <LearningProgress profile={profile} />
        </div>

        <div className="space-y-5">
          <Card>
            <CardHeader title={t("profile.accountTitle")} />
            <dl className="space-y-3 text-sm">
              <div>
                <dt className="text-xs text-slate-500">{t("profile.email")}</dt>
                <dd className="break-all font-medium text-slate-900">{profile.user.email}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">{t("profile.role")}</dt>
                <dd className="font-medium text-slate-900">{roleLabel(profile.user.role)}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">{t("profile.memberSince")}</dt>
                <dd className="font-medium text-slate-900">
                  <time dateTime={profile.user.created_at}>
                    {formatDate(profile.user.created_at)}
                  </time>
                </dd>
              </div>
            </dl>
          </Card>

          <Card>
            <CardHeader title={t("profile.privacyTitle")} />
            <dl className="space-y-2.5 text-sm">
              <div className="flex items-center justify-between gap-3">
                <dt className="text-slate-600">{t("profile.privacyAi")}</dt>
                <dd className="font-medium text-slate-900">
                  {privacy.ai_explanations_enabled ? t("profile.on") : t("profile.off")}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-3">
                <dt className="text-slate-600">{t("profile.privacyCommunity")}</dt>
                <dd className="font-medium text-slate-900">
                  {privacy.community_sharing ? t("profile.on") : t("profile.off")}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-3">
                <dt className="text-slate-600">{t("profile.privacyRetention")}</dt>
                <dd className="font-medium text-slate-900">
                  {t("profile.retentionMonths", { months: privacy.retention_months })}
                </dd>
              </div>
            </dl>
            <Link href="/privacy" className={`${buttonClasses("secondary", "sm")} mt-4`}>
              {t("profile.privacyLink")}
            </Link>
          </Card>
        </div>
      </div>
    </div>
  );
}
