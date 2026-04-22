"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, authApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import {
  DASHBOARD_LANGUAGE_OPTIONS,
  dispatchDashboardLanguageChanged,
  getDashboardLanguageLabelForUi,
  getDashboardLanguageSourceLabelForUi,
  readDashboardLanguagePreference,
  resolveDashboardLanguage,
  translateDashboardText,
  type DashboardLanguagePreference,
  writeDashboardLanguagePreference,
  writeDashboardLanguagePreferenceCookie,
} from "@/lib/dashboard-language";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { DashboardConsoleMap } from "@/components/dashboard-console-map";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { TextField } from "@/components/ui/text-field";
import {
  isLanguagePreferenceDirty,
  isPasswordFormDirty,
  shouldShowPasswordForm,
} from "./state";

export default function SettingsPage() {
  const { user, isLoading } = useAuth();
  const { language, t, applyLanguagePreference } = useDashboardLanguage();
  const router = useRouter();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [passwordSuccess, setPasswordSuccess] = useState(false);
  const [submittingPassword, setSubmittingPassword] = useState(false);
  const [passwordFormExpanded, setPasswordFormExpanded] = useState(false);

  const [languagePreference, setLanguagePreference] = useState<DashboardLanguagePreference>("system");
  const [savedLanguagePreference, setSavedLanguagePreference] = useState<DashboardLanguagePreference>("system");
  const [languageReady, setLanguageReady] = useState(false);
  const [languageNotice, setLanguageNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!isLoading && !user) {
      router.replace("/login");
    }
  }, [isLoading, router, user]);

  useEffect(() => {
    try {
      const savedPreference = readDashboardLanguagePreference(window.localStorage);
      setLanguagePreference(savedPreference);
      setSavedLanguagePreference(savedPreference);
    } catch {
      setLanguagePreference("system");
      setSavedLanguagePreference("system");
    } finally {
      setLanguageReady(true);
    }
  }, []);

  const resolvedLanguage = useMemo(() => {
    if (typeof window === "undefined") {
      return resolveDashboardLanguage(languagePreference, []);
    }
    return resolveDashboardLanguage(languagePreference, window.navigator.languages);
  }, [languagePreference]);
  const passwordFormDirty = isPasswordFormDirty(currentPassword, newPassword, confirmPassword);
  const languagePreferenceDirty = isLanguagePreferenceDirty(languagePreference, savedLanguagePreference);
  const passwordEditorVisible = shouldShowPasswordForm(
    passwordFormExpanded,
    passwordFormDirty,
    passwordSuccess || passwordError.length > 0,
  );

  if (isLoading || !languageReady) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{t("settings.loading")}</div>
      </div>
    );
  }

  if (!user) {
    return null;
  }

  async function handlePasswordSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPasswordError("");
    setPasswordSuccess(false);

    if (newPassword !== confirmPassword) {
      setPasswordError(t("settings.errors.passwordMismatch"));
      return;
    }
    if (newPassword.length < 8) {
      setPasswordError(t("settings.errors.passwordMinLength"));
      return;
    }

    setSubmittingPassword(true);
    try {
      await authApi.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setPasswordSuccess(true);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (error) {
      if (error instanceof ApiError && error.status === 400) {
        setPasswordError(t("settings.errors.currentPasswordIncorrect"));
      } else {
        setPasswordError(t("settings.errors.passwordChangeFailed"));
      }
    } finally {
      setSubmittingPassword(false);
    }
  }

  function handleLanguageSave() {
    const savedUiLanguage = languagePreference === "system" ? resolvedLanguage.effective : languagePreference;

    try {
      writeDashboardLanguagePreference(window.localStorage, languagePreference);
      writeDashboardLanguagePreferenceCookie(document, languagePreference);
      setSavedLanguagePreference(languagePreference);
      dispatchDashboardLanguageChanged(window);
      setLanguageNotice(
        languagePreference === "system"
          ? translateDashboardText(savedUiLanguage, "settings.languageNotice.followBrowser")
          : translateDashboardText(savedUiLanguage, "settings.languageNotice.saved", {
            language: getDashboardLanguageLabelForUi(languagePreference, savedUiLanguage),
          }),
      );
    } catch {
      setLanguageNotice(translateDashboardText(language, "settings.languageNotice.saveFailed"));
    }
  }

  return (
    <div data-testid="settings-page-container" className="space-y-6">
      <PageHeader
        kicker={t("settings.kicker")}
        title={t("settings.title")}
        subtitle={t("settings.subtitle")}
        shellContextVisible
      />

      <DashboardConsoleMap currentPath="/settings" isAdmin={user.role === "admin"} />

      <div className="grid gap-6 xl:grid-cols-[1.08fr_0.72fr]">
        <Surface className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("settings.account")}
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">
                {t("settings.signedInAs", { username: user.username, role: user.role })}
              </h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("settings.accountDescription")}
              </p>
            </div>
            {!passwordEditorVisible ? (
              <Button
                type="button"
                variant="secondary"
                className="w-full justify-center sm:w-auto"
                onClick={() => setPasswordFormExpanded(true)}
              >
                {t("settings.showPasswordForm")}
              </Button>
            ) : null}
          </div>

          {passwordSuccess ? (
            <Notice tone="success">{t("settings.passwordChanged")}</Notice>
          ) : null}
          {passwordError ? <Notice tone="danger">{passwordError}</Notice> : null}

          {!passwordEditorVisible ? (
            <Surface tone="muted" padding="compact" className="space-y-3 shadow-none">
              <div>
                <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                  {t("settings.passwordPanelTitle")}
                </h3>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("settings.passwordPanelDescription")}
                </p>
              </div>
              <p className="text-xs text-[var(--text-tertiary)]">
                {t("settings.passwordFootnote")}
              </p>
            </Surface>
          ) : (
            <form onSubmit={handlePasswordSubmit} className="space-y-4">
              <TextField
                label={t("settings.currentPassword")}
                type="password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                autoComplete="current-password"
                required
              />
              <TextField
                label={t("settings.newPassword")}
                type="password"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                autoComplete="new-password"
                helperText={t("settings.newPasswordHelper")}
                required
              />
              <TextField
                label={t("settings.confirmPassword")}
                type="password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                autoComplete="new-password"
                required
              />
              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <p className="text-xs text-[var(--text-tertiary)]">
                  {t("settings.passwordFootnote")}
                </p>
                <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
                  <Button
                    type="button"
                    variant="secondary"
                    className="flex-1 justify-center sm:flex-none"
                    onClick={() => {
                      setPasswordFormExpanded(false);
                      setPasswordError("");
                      setPasswordSuccess(false);
                    }}
                    disabled={submittingPassword}
                  >
                    {t("settings.hidePasswordForm")}
                  </Button>
                  <Button
                    type="submit"
                    variant={passwordFormDirty ? "primary" : "secondary"}
                    className="flex-1 justify-center sm:flex-none"
                    disabled={submittingPassword || !passwordFormDirty}
                  >
                    {submittingPassword ? t("settings.changingPassword") : t("settings.changePassword")}
                  </Button>
                </div>
              </div>
            </form>
          )}
        </Surface>

        <div>
          <Surface className="space-y-5">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("settings.preferences")}
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("settings.languageTitle")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("settings.languageDescription")}
              </p>
            </div>

            {languageNotice ? <Notice tone="success">{languageNotice}</Notice> : null}

            <SelectField
              label={t("settings.displayLanguage")}
              value={languagePreference}
              onChange={(event) => {
                const nextPreference = event.target.value as DashboardLanguagePreference;
                setLanguagePreference(nextPreference);
                applyLanguagePreference(nextPreference);
                setLanguageNotice(null);
              }}
              options={DASHBOARD_LANGUAGE_OPTIONS.map((option) => ({
                value: option.value,
                label: getDashboardLanguageLabelForUi(option.value, language),
              }))}
            />

            <p className="text-sm leading-6 text-[var(--text-secondary)]">
              {t("settings.languageHint")}
            </p>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-[var(--text-tertiary)]">
                {t("settings.effectiveLanguage")}:{" "}
                {getDashboardLanguageLabelForUi(resolvedLanguage.effective, language)} · {t("settings.preferenceSource")}:{" "}
                {getDashboardLanguageSourceLabelForUi(resolvedLanguage.source, language)}
              </p>
              <Button
                type="button"
                data-testid="settings-save-language"
                className="w-full justify-center sm:w-auto"
                variant={languagePreferenceDirty ? "primary" : "secondary"}
                disabled={!languagePreferenceDirty}
                onClick={handleLanguageSave}
              >
                {t("settings.saveLanguagePreference")}
              </Button>
            </div>
          </Surface>

          <Surface className="mt-6 space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  {t("settings.access")}
                </p>
                <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("settings.currentScopeTitle")}</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("settings.currentScopeDescription")}
                </p>
              </div>
              <ActionLink href="/projects" variant="subtle" className="w-full justify-center px-3 sm:w-auto">
                {t("settings.openProjects")}
              </ActionLink>
            </div>

            <div className="space-y-3 text-sm text-[var(--text-secondary)]">
              <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-muted)] px-4 py-3">
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  {t("settings.roleLabel")}
                </p>
                <p className="mt-2 text-sm font-medium text-[var(--text-primary)]">{user.role}</p>
              </div>

              <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-muted)] px-4 py-3">
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  {t("route.projects")}
                </p>
                <p className="mt-2 text-sm font-medium text-[var(--text-primary)]">
                  {translateDashboardText(language, "settings.workspaceCount", {
                    count: user.projects.length,
                  })}
                </p>
                <AccessibleProjectLinks projectIds={user.projects} />
              </div>
            </div>
          </Surface>
        </div>
      </div>
    </div>
  );
}

export function AccessibleProjectLinks({ projectIds }: { projectIds: string[] }) {
  const { t } = useDashboardLanguage();

  if (projectIds.length === 0) {
    return (
      <EmptyState
        title={t("settings.noWorkspacesTitle")}
        description={t("settings.noWorkspacesDescription")}
        className="mt-3 px-4 py-8"
      />
    );
  }

  return (
    <ul className="mt-3 flex flex-wrap gap-2">
      {projectIds.map((projectId) => (
        <li key={projectId}>
          <Link
            href={`/projects/${encodeURIComponent(projectId)}`}
            className="inline-flex break-all rounded-full border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-3 py-1 text-xs font-medium text-[var(--text-primary)] transition hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)]"
          >
            {projectId}
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Notice({ children, tone }: { children: string; tone: "success" | "danger" }) {
  const toneClasses = {
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
    danger: "border-rose-200 bg-rose-50 text-rose-800",
  };

  return <div className={`rounded-[1rem] border px-4 py-3 text-sm ${toneClasses[tone]}`}>{children}</div>;
}
