"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import type { DashboardRouteContext } from "@/components/navbar";
import type { CurrentUser } from "@/types/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { Button } from "./button";

function roleLabel(role: CurrentUser["role"] | undefined, accountLabel: string, adminLabel: string, pmLabel: string): string {
  if (role === "admin") {
    return adminLabel;
  }
  if (role === "pm") {
    return pmLabel;
  }
  return accountLabel;
}

function getInitials(username: string): string {
  const parts = username
    .split(/[\s._-]+/)
    .map((part) => part.trim())
    .filter(Boolean);

  if (parts.length === 0) {
    return "OH";
  }

  if (parts.length === 1) {
    return parts[0].slice(0, 2).toUpperCase();
  }

  return `${parts[0][0] ?? ""}${parts[1][0] ?? ""}`.toUpperCase();
}

export function PlatformAppbar({
  routeContext,
  user,
  isLoading,
  onLogout,
}: {
  routeContext: DashboardRouteContext;
  user: CurrentUser | null;
  isLoading: boolean;
  onLogout: () => Promise<void>;
}) {
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const { t } = useDashboardLanguage();
  const initials = useMemo(() => (user ? getInitials(user.username) : "OH"), [user]);

  async function handleLogout() {
    setIsLoggingOut(true);
    try {
      await onLogout();
    } finally {
      setIsLoggingOut(false);
    }
  }

  return (
    <header data-testid="platform-appbar" className="bg-[var(--surface-app)]">
      <div className="flex items-start justify-between gap-4 px-4 py-3 sm:px-5 lg:px-6 xl:px-8">
        <div className="min-w-0">
          <p className="text-[0.68rem] font-semibold uppercase tracking-[0.12em] text-[var(--text-tertiary)]">
            {t("app.currentSection")}
          </p>
          <h2 className="mt-1 truncate text-sm font-semibold text-[var(--text-primary)] sm:text-base">
            {routeContext.label}
          </h2>
          <p className="mt-1 hidden max-w-2xl text-sm text-[var(--text-secondary)] md:block">
            {routeContext.subtitle}
          </p>
          {routeContext.projectId ? (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span className="text-[0.68rem] font-semibold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">
                {t("app.currentProject")}
              </span>
              <span className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-[11px] py-[5px] font-mono text-[0.76rem] text-[var(--text-primary)]">
                {routeContext.projectId}
              </span>
              <Link
                href={routeContext.projectHref ?? "/projects"}
                className="inline-flex h-8 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-[11px] text-[0.78rem] font-medium text-[var(--text-primary)] transition hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)]"
              >
                {t("workspace.tabs.overview")}
              </Link>
              <Link
                href={`${routeContext.projectHref}/settings`}
                className="inline-flex h-8 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-[11px] text-[0.78rem] font-medium text-[var(--text-primary)] transition hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)]"
              >
                {t("workspace.tabs.settings")}
              </Link>
            </div>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center gap-4">
          {user ? (
            <details className="group relative [&_summary::-webkit-details-marker]:hidden">
              <summary className="grid h-[34px] w-[34px] cursor-pointer list-none place-items-center rounded-full bg-[#141816] text-[0.74rem] font-bold tracking-[0.08em] text-white shadow-[0_1px_1px_rgba(20,24,22,0.05)] transition hover:-translate-y-px">
                {initials}
              </summary>
              <div className="absolute right-0 top-[calc(100%+10px)] w-56 rounded-[14px] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-3 shadow-[var(--dashboard-shadow-raised)]">
                <p className="truncate text-sm font-semibold text-[var(--text-primary)]">{user.username}</p>
                <p className="mt-1 text-[0.68rem] uppercase tracking-[0.08em] text-[var(--text-tertiary)]">
                  {roleLabel(user.role, t("app.account"), t("app.admin"), t("app.pm"))}
                </p>
                <Button
                  onClick={() => {
                    void handleLogout();
                  }}
                  disabled={isLoggingOut || isLoading}
                  variant="secondary"
                  size="sm"
                  className="mt-3 w-full"
                >
                  {isLoggingOut ? t("app.signingOut") : t("app.signOut")}
                </Button>
              </div>
            </details>
          ) : null}
        </div>
      </div>
    </header>
  );
}
