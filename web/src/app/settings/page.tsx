"use client";

import { useEffect, useMemo, useState } from "react";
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
  type DashboardLanguagePreference,
  type DashboardLanguageCode,
  writeDashboardLanguagePreference,
} from "@/lib/dashboard-language";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { TextField } from "@/components/ui/text-field";

export default function SettingsPage() {
  const { user, isLoading } = useAuth();
  const { language, t } = useDashboardLanguage();
  const router = useRouter();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [passwordSuccess, setPasswordSuccess] = useState(false);
  const [submittingPassword, setSubmittingPassword] = useState(false);

  const [languagePreference, setLanguagePreference] = useState<DashboardLanguagePreference>("system");
  const [languageReady, setLanguageReady] = useState(false);
  const [languageNotice, setLanguageNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!isLoading && !user) {
      router.replace("/login");
    }
  }, [isLoading, router, user]);

  useEffect(() => {
    try {
      setLanguagePreference(readDashboardLanguagePreference(window.localStorage));
    } catch {
      setLanguagePreference("system");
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
      setPasswordError(language === "zh-CN" ? "两次输入的新密码不一致。" : "New passwords do not match.");
      return;
    }
    if (newPassword.length < 8) {
      setPasswordError(language === "zh-CN" ? "新密码至少需要 8 个字符。" : "New password must be at least 8 characters.");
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
        setPasswordError(language === "zh-CN" ? "当前密码不正确。" : "Current password is incorrect.");
      } else {
        setPasswordError(language === "zh-CN" ? "修改密码失败，请重试。" : "Failed to change password. Please try again.");
      }
    } finally {
      setSubmittingPassword(false);
    }
  }

  function handleLanguageSave() {
    const savedUiLanguage = languagePreference === "system" ? resolvedLanguage.effective : languagePreference;

    try {
      writeDashboardLanguagePreference(window.localStorage, languagePreference);
      dispatchDashboardLanguageChanged(window);
      setLanguageNotice(
        languagePreference === "system"
          ? getLanguageSystemNotice(savedUiLanguage)
          : getLanguageSavedNotice(savedUiLanguage, languagePreference),
      );
    } catch {
      setLanguageNotice(
        savedUiLanguage === "zh-CN"
          ? "无法在当前浏览器中保存语言偏好。"
          : "Failed to save the language preference in this browser.",
      );
    }
  }

  return (
    <div data-testid="settings-page-container" className="space-y-6">
      <PageHeader
        kicker={t("settings.kicker")}
        title={t("settings.title")}
        subtitle={t("settings.subtitle")}
      />

      <div className="grid gap-6 xl:grid-cols-[1.08fr_0.72fr]">
        <Surface className="space-y-5">
          <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("settings.account")}
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">
              {formatSignedInHeadline(language, user.username, user.role)}
              </h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {t("settings.accountDescription")}
              </p>
            </div>

          {passwordSuccess ? (
            <Notice tone="success">{t("settings.passwordChanged")}</Notice>
          ) : null}
          {passwordError ? <Notice tone="danger">{passwordError}</Notice> : null}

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
              <Button type="submit" disabled={submittingPassword}>
                {submittingPassword ? t("settings.changingPassword") : t("settings.changePassword")}
              </Button>
            </div>
          </form>
        </Surface>

        <div className="space-y-6">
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
                setLanguagePreference(event.target.value as DashboardLanguagePreference);
                setLanguageNotice(null);
              }}
              options={DASHBOARD_LANGUAGE_OPTIONS.map((option) => ({
                value: option.value,
                label: getDashboardLanguageLabelForUi(option.value, language),
              }))}
            />

            <p className="text-sm leading-6 text-[var(--text-secondary)]">
              {language === "zh-CN"
                ? "首次访问时默认跟随浏览器语言。只要你做出明确选择，我们就会在这里持续保存。"
                : "On first visit we default to your browser language. After you choose one, we keep that preference here."}
            </p>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-[var(--text-tertiary)]">
                {t("settings.effectiveLanguage")}:{" "}
                {getDashboardLanguageLabelForUi(resolvedLanguage.effective, language)} · {t("settings.preferenceSource")}:{" "}
                {getDashboardLanguageSourceLabelForUi(resolvedLanguage.source, language)}
              </p>
              <Button type="button" variant="secondary" onClick={handleLanguageSave}>
                {t("settings.saveLanguagePreference")}
              </Button>
            </div>
          </Surface>

          <Surface className="space-y-4">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("settings.notes")}
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("settings.scopeTitle")}</h2>
            </div>
            <div className="space-y-3">
              <ScopeNoteItem
                badge={t("settings.accountScopeBadge")}
                title={t("settings.accountScopeTitle")}
                description={t("settings.accountScopeDescription")}
              />
              <ScopeNoteItem
                badge={t("settings.authScopeBadge")}
                title={t("settings.authScopeTitle")}
                description={t("settings.authScopeDescription")}
              />
            </div>
          </Surface>
        </div>
      </div>
    </div>
  );
}

function formatSignedInHeadline(language: DashboardLanguageCode, username: string, role: string) {
  if (language === "zh-CN") {
    return `当前登录：${username}（${role}）`;
  }

  return `Signed in as ${username} (${role})`;
}

function getLanguageSavedNotice(
  language: DashboardLanguageCode,
  preference: Exclude<DashboardLanguagePreference, "system">,
) {
  if (language === "zh-CN") {
    return `已将 ${getDashboardLanguageLabelForUi(preference, language)} 保存为当前控制台语言。`;
  }

  return `${getDashboardLanguageLabelForUi(preference, language)} is now saved for this dashboard.`;
}

function getLanguageSystemNotice(language: DashboardLanguageCode) {
  if (language === "zh-CN") {
    return "控制台语言现在会跟随浏览器默认语言。";
  }

  return "Dashboard language now follows your browser default.";
}

function Notice({ children, tone }: { children: string; tone: "success" | "danger" }) {
  const toneClasses = {
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
    danger: "border-rose-200 bg-rose-50 text-rose-800",
  };

  return <div className={`rounded-[1rem] border px-4 py-3 text-sm ${toneClasses[tone]}`}>{children}</div>;
}

function ScopeNoteItem({
  badge,
  title,
  description,
}: {
  badge: string;
  title: string;
  description: string;
}) {
  return (
    <div className="flex gap-3 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <span className="inline-flex h-fit rounded-full bg-[var(--surface-panel)] px-2.5 py-1 text-[11px] font-semibold text-[var(--text-secondary)]">
        {badge}
      </span>
      <div>
        <p className="text-sm font-medium text-[var(--text-primary)]">{title}</p>
        <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
      </div>
    </div>
  );
}
