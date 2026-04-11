"use client";

import { useState } from "react";
import type { DashboardRouteContext } from "@/components/navbar";
import type { CurrentUser } from "@/types/api";

function roleLabel(role: CurrentUser["role"] | undefined): string {
  if (role === "admin") {
    return "Admin";
  }
  if (role === "pm") {
    return "PM";
  }
  return "Account";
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

  async function handleLogout() {
    setIsLoggingOut(true);
    try {
      await onLogout();
    } finally {
      setIsLoggingOut(false);
    }
  }

  return (
    <header
      data-testid="platform-appbar"
      className="sticky top-0 z-20 border-b border-[var(--border-subtle)] bg-[color:color-mix(in_srgb,var(--surface-panel)_88%,white_12%)]/95 backdrop-blur"
    >
      <div className="flex min-h-18 items-center justify-between gap-4 px-4 py-3 sm:px-5 lg:px-6 xl:px-8">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-secondary)]">
              Platform Preview
            </span>
            <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)]">
              {routeContext.label}
            </span>
          </div>
          <p className="mt-2 truncate text-sm text-[var(--text-secondary)]">
            {routeContext.subtitle}
          </p>
        </div>

        <div className="flex items-center gap-2 sm:gap-3">
          <div className="hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2 text-right shadow-[var(--dashboard-shadow-soft)] sm:block">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
              {isLoading ? "Loading" : roleLabel(user?.role)}
            </p>
            <p className="max-w-40 truncate text-sm font-medium text-[var(--text-primary)]">
              {isLoading ? "Loading account..." : user?.username ?? "Unknown user"}
            </p>
          </div>

          <button
            type="button"
            onClick={() => {
              void handleLogout();
            }}
            disabled={isLoggingOut}
            className="inline-flex items-center justify-center rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2 text-sm font-medium text-[var(--text-primary)] shadow-[var(--dashboard-shadow-soft)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isLoggingOut ? "Signing out..." : "Sign out"}
          </button>
        </div>
      </div>
    </header>
  );
}
