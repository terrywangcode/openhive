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
        kicker="Settings"
        title="Settings"
        subtitle="Account-level security settings for the currently signed-in dashboard user."
      />

      <div className="grid gap-6 xl:grid-cols-[1.08fr_0.72fr]">
        <Surface className="space-y-5">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              Account
            </p>
            <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">
              Signed in as {user.username} ({user.role})
            </h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Password changes are account-level only in the current dashboard.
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
                {submittingPassword ? "Changing password..." : "Change password"}
              </Button>
            </div>
          </form>
        </Surface>

        <div className="space-y-6">
          <Surface className="space-y-5">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                Preferences
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">Language</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Choose the dashboard language for this browser.
              </p>
            </div>

            {languageNotice ? <Notice tone="success">{languageNotice}</Notice> : null}

            <SelectField
              label="Display language"
              value={languagePreference}
              onChange={(event) => {
                setLanguagePreference(event.target.value as DashboardLanguagePreference);
                setLanguageNotice(null);
              }}
              options={DASHBOARD_LANGUAGE_OPTIONS.map((option) => ({ value: option.value, label: option.label }))}
            />

            <p className="text-sm leading-6 text-[var(--text-secondary)]">
              On first visit we default to your browser language. After you choose one, we keep
              that preference here.
            </p>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-[var(--text-tertiary)]">
                Effective language: {getDashboardLanguageLabel(resolvedLanguage.effective)} · Preference source:{" "}
                {getDashboardLanguageSourceLabel(resolvedLanguage.source)}
              </p>
              <Button type="button" variant="secondary" onClick={handleLanguageSave}>
                Save language preference
              </Button>
            </div>
          </Surface>

          <Surface className="space-y-4">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                Notes
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">Current scope</h2>
            </div>
            <div className="space-y-3">
              <ScopeNoteItem
                badge="Account"
                title="No workspace-wide controls here"
                description="Organization defaults and project controls live elsewhere in the real dashboard."
              />
              <ScopeNoteItem
                badge="Auth"
                title="Cookie-based session"
                description="Account settings stay focused on user security, not platform configuration."
              />
            </div>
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
