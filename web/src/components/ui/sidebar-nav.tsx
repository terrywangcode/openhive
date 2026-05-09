"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import type { DashboardNavItem, DashboardNavSection, DashboardRouteContext } from "@/components/navbar";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { CurrentUser } from "@/types/api";
import { Button } from "./button";

function flattenSections(sections: DashboardNavSection[]): DashboardNavItem[] {
  return sections.flatMap((section) => section.items);
}

function SidebarCount({ count }: { count?: string }) {
  if (!count) {
    return null;
  }

  return (
    <span className="inline-flex min-w-6 items-center justify-center rounded-full bg-[var(--surface-panel-tint)] px-2 py-0.5 text-[0.72rem] font-medium text-[var(--text-tertiary)]">
      {count}
    </span>
  );
}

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

function DesktopNavLink({
  item,
  pathname,
  showLabels,
}: {
  item: DashboardNavItem;
  pathname: string;
  showLabels: boolean;
}) {
  const isActive = item.match(pathname);
  const Icon = item.icon;

  return (
    <Link
      href={item.href}
      aria-label={item.label}
      title={item.label}
      className={[
        "group flex min-h-11 cursor-pointer items-center rounded-[var(--dashboard-radius-sm)] text-[0.94rem] font-medium transition",
        showLabels
          ? "justify-between gap-3 px-3 py-2.5"
          : "justify-center px-0 py-2.5",
        isActive
          ? "bg-[#ebede8] text-[var(--text-primary)]"
          : "text-[var(--text-secondary)] hover:bg-[#ebede8] hover:text-[var(--text-primary)]",
      ].join(" ")}
    >
        <span className="inline-flex min-w-0 items-center gap-3">
        <Icon className="h-[1.05rem] w-[1.05rem] shrink-0" />
        {showLabels ? (
          <span className="hidden truncate lg:inline">{item.label}</span>
        ) : (
          <span className="sr-only">{item.label}</span>
        )}
      </span>
      {showLabels ? (
        <span className="hidden lg:inline-flex">
          <SidebarCount count={item.count} />
        </span>
      ) : null}
    </Link>
  );
}

function MobileNavLink({ item, pathname }: { item: DashboardNavItem; pathname: string }) {
  const isActive = item.match(pathname);
  const Icon = item.icon;

  return (
    <Link
      href={item.href}
      aria-label={item.label}
      className={[
        "inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-full border px-3 py-2 text-sm font-medium whitespace-nowrap transition",
        isActive
          ? "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--text-primary)]"
          : "border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[#ebede8] hover:text-[var(--text-primary)]",
      ].join(" ")}
    >
      <Icon className="h-4 w-4" />
      <span>{item.label}</span>
      <SidebarCount count={item.count} />
    </Link>
  );
}

const MOBILE_PRIMARY_HREFS = new Set(["/projects", "/usage", "/audit"]);

function SidebarAccountFooter({
  user,
  isCollapsed,
  isLoading,
  onLogout,
}: {
  user: CurrentUser | null;
  isCollapsed: boolean;
  isLoading: boolean;
  onLogout: () => Promise<void>;
}) {
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const { t } = useDashboardLanguage();
  const initials = useMemo(() => (user ? getInitials(user.username) : "OH"), [user]);
  const role = roleLabel(user?.role, t("app.account"), t("app.admin"), t("app.pm"));

  async function handleLogout() {
    setIsLoggingOut(true);
    try {
      await onLogout();
    } finally {
      setIsLoggingOut(false);
    }
  }

  if (!user) {
    return null;
  }

  const compactMenu = (
    <details
      className={[
        "group relative mt-3 justify-center [&_summary::-webkit-details-marker]:hidden",
        isCollapsed ? "flex" : "flex lg:hidden",
      ].join(" ")}
    >
      <summary
        aria-label={t("app.account")}
        className="grid h-11 w-11 cursor-pointer list-none place-items-center rounded-full bg-[#141816] text-[0.74rem] font-bold tracking-[0.08em] text-white transition hover:-translate-y-px"
      >
        {initials}
      </summary>
      <div className="absolute bottom-0 left-[calc(100%+10px)] z-20 w-56 rounded-[14px] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-3 shadow-[var(--dashboard-shadow-raised)]">
        <p className="truncate text-sm font-semibold text-[var(--text-primary)]">{user.username}</p>
        <p className="mt-1 text-[0.68rem] uppercase tracking-[0.08em] text-[var(--text-tertiary)]">{role}</p>
        <Link
          href="/settings"
          className="mt-3 inline-flex h-8 w-full items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-[11px] text-[0.78rem] font-medium text-[var(--text-primary)] transition hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)]"
        >
          {t("app.account")}
        </Link>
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
  );

  if (isCollapsed) {
    return compactMenu;
  }

  return (
    <>
      {compactMenu}
      <div className="mt-3 hidden rounded-[1rem] border border-[var(--border-subtle)] bg-[color:color-mix(in_srgb,var(--surface-panel)_68%,white_32%)] p-3 lg:block">
        <div className="flex items-center gap-3">
          <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-[#141816] text-[0.7rem] font-bold tracking-[0.08em] text-white">
            {initials}
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-[var(--text-primary)]">{user.username}</p>
            <p className="mt-0.5 text-[0.68rem] uppercase tracking-[0.08em] text-[var(--text-tertiary)]">{role}</p>
          </div>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2">
          <Link
            href="/settings"
            className="inline-flex h-8 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-[11px] text-[0.78rem] font-medium text-[var(--text-primary)] transition hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)]"
          >
            {t("app.account")}
          </Link>
          <Button
            onClick={() => {
              void handleLogout();
            }}
            disabled={isLoggingOut || isLoading}
            variant="secondary"
            size="sm"
            className="w-full"
          >
            {isLoggingOut ? t("app.signingOut") : t("app.signOut")}
          </Button>
        </div>
      </div>
    </>
  );
}

export function SidebarNav({
  sections,
  pathname,
  user,
  routeContext,
  isCollapsed,
  isLoading,
  onToggleCollapsed,
  onLogout,
}: {
  sections: DashboardNavSection[];
  pathname: string;
  user: CurrentUser | null;
  routeContext: DashboardRouteContext;
  isCollapsed: boolean;
  isLoading: boolean;
  onToggleCollapsed: () => void;
  onLogout: () => Promise<void>;
}) {
  const { t } = useDashboardLanguage();

  const mobileItems = flattenSections(sections);
  const activeMobileItem = mobileItems.find((item) => item.match(pathname));
  const primaryMobileItems = mobileItems.filter((item) => MOBILE_PRIMARY_HREFS.has(item.href));
  const promotedActiveItem =
    activeMobileItem && !MOBILE_PRIMARY_HREFS.has(activeMobileItem.href) ? activeMobileItem : null;
  const visibleMobileItems = promotedActiveItem
    ? [...primaryMobileItems, promotedActiveItem]
    : primaryMobileItems;
  const overflowMobileItems = mobileItems.filter(
    (item) => !visibleMobileItems.some((visibleItem) => visibleItem.href === item.href),
  );
  const showDesktopLabels = !isCollapsed;
  const desktopWidthClass = isCollapsed ? "lg:w-[5.5rem]" : "lg:w-[14.5rem]";
  const sectionLabelClass = showDesktopLabels
    ? "hidden px-3 text-[0.68rem] font-semibold uppercase tracking-[0.08em] text-[var(--text-tertiary)] lg:block"
    : "hidden";

  return (
    <>
      <div className="border-b border-[var(--border-subtle)] bg-[color:color-mix(in_srgb,var(--surface-panel)_92%,white_8%)] md:hidden">
        <div className="flex items-center justify-between gap-3 px-4 py-4">
          <Link href="/projects" className="flex min-h-11 cursor-pointer items-center gap-3 rounded-[12px] px-1 py-1">
            <div className="grid h-8 w-8 place-items-center rounded-full bg-[var(--text-primary)] text-[10px] font-bold tracking-[0.08em] text-white">
              OH
            </div>
            <div>
              <p className="text-[0.82rem] font-semibold leading-[1.1] text-[var(--text-primary)]">OpenHive</p>
            </div>
          </Link>
          <div className="text-right">
            <p className="text-xs font-medium text-[var(--text-primary)]">{t("app.platform")}</p>
            <p className="text-[0.74rem] text-[var(--text-secondary)]">{routeContext.label}</p>
          </div>
        </div>
        <nav
          aria-label="Mobile dashboard navigation"
          data-testid="mobile-dashboard-nav"
          className="px-4 pb-4"
        >
          <div className="flex flex-wrap gap-2">
            {visibleMobileItems.map((item) => (
              <MobileNavLink key={item.href} item={item} pathname={pathname} />
            ))}
            {overflowMobileItems.length > 0 ? (
              <details className="group relative [&_summary::-webkit-details-marker]:hidden">
                <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-2 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2 text-sm font-medium whitespace-nowrap text-[var(--text-secondary)] transition hover:border-[var(--border-strong)] hover:bg-[#ebede8] hover:text-[var(--text-primary)]">
                  {t("app.more")}
                  <span aria-hidden="true" className="text-[0.72rem] transition group-open:rotate-180">⌄</span>
                </summary>
                <div className="absolute left-0 z-20 mt-2 w-64 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-2 shadow-[var(--dashboard-shadow-raised)]">
                  <p className="px-3 py-2 text-[0.68rem] font-semibold uppercase tracking-[0.12em] text-[var(--text-tertiary)]">
                    {t("app.moreSections")}
                  </p>
                  <div className="grid gap-1">
                    {overflowMobileItems.map((item) => (
                      <MobileNavLink key={item.href} item={item} pathname={pathname} />
                    ))}
                  </div>
                </div>
              </details>
            ) : null}
          </div>
        </nav>
      </div>

      <aside
        data-testid="sidebar-nav"
        data-sidebar-collapsed={isCollapsed ? "true" : "false"}
        className={[
          "hidden border-r border-[var(--border-subtle)] bg-[#f3f4f0] md:sticky md:top-0 md:flex md:h-screen md:w-[5.5rem] md:self-start md:flex-col md:px-3 md:py-[18px] lg:px-[14px]",
          desktopWidthClass,
        ].join(" ")}
      >
        <div
          className={showDesktopLabels
            ? "flex items-start justify-between gap-2"
            : "flex flex-col items-center justify-center gap-2"}
        >
          <Link
            href="/projects"
            aria-label="OpenHive"
            className={[
              "group flex min-h-11 min-w-0 cursor-pointer items-center gap-3 rounded-[12px] px-2 py-1.5 transition hover:bg-[color:color-mix(in_srgb,var(--accent-soft)_70%,white_30%)]",
              showDesktopLabels ? "flex-1" : "justify-center",
            ].join(" ")}
          >
            <div className="grid h-[30px] w-[30px] shrink-0 place-items-center rounded-full bg-[#131816] text-[0.68rem] font-bold tracking-[0.08em] text-white">
              OH
            </div>
            {showDesktopLabels ? (
              <div className="hidden min-w-0 lg:block">
                <p className="truncate text-[0.82rem] font-semibold leading-[1.1] text-[var(--text-primary)]">
                  OpenHive
                </p>
              </div>
            ) : null}
          </Link>

          <button
            type="button"
            onClick={onToggleCollapsed}
            aria-label={isCollapsed ? t("app.sidebarExpand") : t("app.sidebarCollapse")}
            className={[
              "grid h-11 w-11 shrink-0 cursor-pointer place-items-center rounded-[10px] bg-transparent text-[var(--text-secondary)] transition hover:bg-[#ebede8] hover:text-[var(--text-primary)]",
              showDesktopLabels ? "hidden lg:grid" : "lg:grid",
            ].join(" ")}
          >
            <span className="grid h-4 w-5 grid-cols-2 gap-[1px] rounded-[6px] border border-[var(--border-strong)] bg-[var(--surface-panel)] p-[1px]">
              <span className="rounded-[3px] bg-[var(--surface-panel)]" />
              <span
                className={[
                  "rounded-[3px] border-l border-[var(--border-strong)] bg-[var(--surface-panel)] transition-transform",
                  isCollapsed ? "-translate-x-[1px]" : "",
                ].join(" ")}
              />
            </span>
          </button>
        </div>

        <nav
          aria-label="Dashboard navigation"
          className="dashboard-scrollbar-hidden mt-5 flex-1 space-y-4 overflow-y-auto pb-4"
        >
          {sections.map((section) => (
            <div key={section.id} className="space-y-2">
              <p className={sectionLabelClass}>{section.label}</p>
              <div className="space-y-1">
                {section.items.map((item) => (
                  <DesktopNavLink
                    key={item.href}
                    item={item}
                    pathname={pathname}
                    showLabels={showDesktopLabels}
                  />
                ))}
              </div>
            </div>
          ))}
        </nav>

        <SidebarAccountFooter
          user={user}
          isCollapsed={isCollapsed}
          isLoading={isLoading}
          onLogout={onLogout}
        />
      </aside>
    </>
  );
}
