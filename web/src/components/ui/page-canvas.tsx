"use client";

import type { DashboardRouteContext } from "@/components/navbar";
import type { ReactNode } from "react";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";

export function PageCanvas({
  children,
  routeContext,
}: {
  children: ReactNode;
  routeContext: DashboardRouteContext;
}) {
  const { t } = useDashboardLanguage();

  return (
    <main className="min-w-0 flex-1 px-4 pb-[18px] sm:px-5 lg:px-[18px] xl:px-[18px]">
      <div
        data-testid="page-canvas"
        className="rounded-[var(--dashboard-radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4 shadow-[var(--dashboard-shadow-soft)] sm:px-5 sm:py-[18px] lg:px-[22px]"
      >
        <div className="flex flex-wrap items-center gap-2 pb-3 text-[0.8rem] text-[var(--text-tertiary)]">
          <span className="truncate">{t("app.platform")}</span>
          {routeContext.parentLabel ? (
            <>
              <span>/</span>
              <span className="truncate">{routeContext.parentLabel}</span>
            </>
          ) : null}
          {routeContext.projectId ? (
            <>
              <span>/</span>
              <span className="truncate font-mono">{routeContext.projectId}</span>
            </>
          ) : null}
          <span>/</span>
          <span className="truncate">{routeContext.label}</span>
        </div>
        {children}
      </div>
    </main>
  );
}
