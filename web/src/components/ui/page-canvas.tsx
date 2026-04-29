"use client";

import type { DashboardRouteContext } from "@/components/navbar";
import type { ReactNode } from "react";
import Link from "next/link";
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
    <main className="min-w-0 flex-1 px-4 pb-[18px] pt-1 sm:px-5 sm:pt-2 lg:px-6 xl:px-8">
      <div data-testid="page-canvas" className="space-y-3">
        <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-2 text-[0.78rem] text-[var(--text-tertiary)]">
          <Link
            href="/projects"
            className="inline-flex min-h-11 items-center truncate rounded-[0.6rem] px-1 transition hover:text-[var(--text-primary)] hover:underline md:min-h-0 md:px-0"
          >
            {t("app.platform")}
          </Link>
          {routeContext.parentLabel ? (
            <>
              <span>/</span>
              {routeContext.parentHref ? (
                <Link
                  href={routeContext.parentHref}
                  className="inline-flex min-h-11 items-center truncate rounded-[0.6rem] px-1 transition hover:text-[var(--text-primary)] hover:underline md:min-h-0 md:px-0"
                >
                  {routeContext.parentLabel}
                </Link>
              ) : (
                <span className="truncate">{routeContext.parentLabel}</span>
              )}
            </>
          ) : null}
          {routeContext.projectId && routeContext.label !== routeContext.projectId ? (
            <>
              <span>/</span>
              {routeContext.projectHref ? (
                <Link
                  href={routeContext.projectHref}
                  className="inline-flex min-h-11 items-center truncate rounded-[0.6rem] px-1 font-mono transition hover:text-[var(--text-primary)] hover:underline md:min-h-0 md:px-0"
                >
                  {routeContext.projectId}
                </Link>
              ) : (
                <span className="truncate font-mono">{routeContext.projectId}</span>
              )}
            </>
          ) : null}
          <span>/</span>
          <span className="truncate text-[var(--text-secondary)]">{routeContext.label}</span>
        </nav>
        {children}
      </div>
    </main>
  );
}
