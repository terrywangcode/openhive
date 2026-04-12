"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, authApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import {
  DASHBOARD_LANGUAGE_OPTIONS,
  dispatchDashboardLanguageChanged,
  getDashboardLanguageLabel,
  getDashboardLanguageSourceLabel,
  readDashboardLanguagePreference,
  resolveDashboardLanguage,
  type DashboardLanguagePreference,
  writeDashboardLanguagePreference,
} from "@/lib/dashboard-language";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { PageHeader } from "@/components/ui/page-header";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { TextField } from "@/components/ui/text-field";

export default function SettingsPage() {
  const { user, isLoading } = useAuth();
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
        <div className="text-[var(--text-secondary)]">Loading settings...</div>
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
      setPasswordError("New passwords do not match.");
      return;
    }
    if (newPassword.length < 8) {
      setPasswordError("New password must be at least 8 characters.");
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
        setPasswordError("Current password is incorrect.");
      } else {
        setPasswordError("Failed to change password. Please try again.");
      }
    } finally {
      setSubmittingPassword(false);
    }
  }

  function handleLanguageSave() {
    try {
      writeDashboardLanguagePreference(window.localStorage, languagePreference);
      dispatchDashboardLanguageChanged(window);
      setLanguageNotice(
        languagePreference === "system"
          ? "Dashboard language now follows your browser default."
          : `${getDashboardLanguageLabel(languagePreference)} is now saved for this dashboard.`,
      );
    } catch {
      setLanguageNotice("Failed to save the language preference in this browser.");
    }
  }

  return (
    <div data-testid="settings-page-container" className="space-y-6">
      <PageHeader
        kicker="Preferences"
        title="Settings"
        subtitle="Manage account security and dashboard language from one shared operational surface."
      />

      <Surface tone="tint" padding="compact" className="flex flex-wrap items-center gap-3 sm:gap-4">
        <Chip tone="accent">Signed in as {user.username}</Chip>
        <Chip tone="neutral">Role: {user.role}</Chip>
        <Chip tone="neutral">Language source: {getDashboardLanguageSourceLabel(resolvedLanguage.source)}</Chip>
      </Surface>

      <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <Surface className="space-y-5">
          <div>
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">Account security</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Keep your operator account secure without leaving the shared dashboard settings system.
            </p>
          </div>

          {passwordSuccess ? (
            <Notice tone="success">Password changed successfully.</Notice>
          ) : null}
          {passwordError ? <Notice tone="danger">{passwordError}</Notice> : null}

          <form onSubmit={handlePasswordSubmit} className="space-y-4">
            <TextField
              label="Current password"
              type="password"
              value={currentPassword}
              onChange={(event) => setCurrentPassword(event.target.value)}
              autoComplete="current-password"
              required
            />
            <TextField
              label="New password"
              type="password"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              autoComplete="new-password"
              helperText="Use at least 8 characters."
              required
            />
            <TextField
              label="Confirm new password"
              type="password"
              value={confirmPassword}
              onChange={(event) => setConfirmPassword(event.target.value)}
              autoComplete="new-password"
              required
            />
            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <p className="text-xs text-[var(--text-tertiary)]">
                This updates the password for your dashboard sign-in only.
              </p>
              <Button type="submit" disabled={submittingPassword}>
                {submittingPassword ? "Updating password..." : "Update password"}
              </Button>
            </div>
          </form>
        </Surface>

        <div className="space-y-6">
          <Surface className="space-y-5">
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Dashboard language</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Language preference lives here in Settings, not in the shared app bar or page-level chrome.
              </p>
            </div>

            {languageNotice ? <Notice tone="success">{languageNotice}</Notice> : null}

            <SelectField
              label="Dashboard language"
              value={languagePreference}
              onChange={(event) => {
                setLanguagePreference(event.target.value as DashboardLanguagePreference);
                setLanguageNotice(null);
              }}
              options={DASHBOARD_LANGUAGE_OPTIONS.map((option) => ({ value: option.value, label: option.label }))}
              helperText="Choose a saved language or let the dashboard follow the browser locale on first visit."
            />

            <div className="grid gap-4 sm:grid-cols-2">
              <PreferenceCard
                label="Effective language"
                value={getDashboardLanguageLabel(resolvedLanguage.effective)}
              />
              <PreferenceCard
                label="Preference source"
                value={getDashboardLanguageSourceLabel(resolvedLanguage.source)}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-[var(--text-tertiary)]">
                Saved choices persist in this browser. System mode follows the first supported browser language.
              </p>
              <Button type="button" variant="secondary" onClick={handleLanguageSave}>
                Save language preference
              </Button>
            </div>
          </Surface>

          <Surface tone="muted" className="space-y-4">
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Localization policy</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                The dashboard can follow browser locale on first visit, but explicit operator choice always wins after it is saved.
              </p>
            </div>
            <ul className="space-y-2 text-sm text-[var(--text-secondary)]">
              <li>- Language preference remains Settings-owned.</li>
              <li>- The app bar stays focused on navigation and operator actions.</li>
              <li>- New dashboard copy should scale cleanly beyond two languages.</li>
            </ul>
          </Surface>
        </div>
      </div>
    </div>
  );
}

function Notice({ children, tone }: { children: string; tone: "success" | "danger" }) {
  const toneClasses = {
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
    danger: "border-rose-200 bg-rose-50 text-rose-800",
  };

  return <div className={`rounded-[1rem] border px-4 py-3 text-sm ${toneClasses[tone]}`}>{children}</div>;
}

function PreferenceCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</p>
      <p className="mt-2 text-sm font-medium text-[var(--text-primary)]">{value}</p>
    </div>
  );
}
