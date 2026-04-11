"use client";

import Link from "next/link";
import type { DashboardNavItem, DashboardNavSection } from "@/components/navbar";
import type { CurrentUser } from "@/types/api";

function flattenSections(sections: DashboardNavSection[]): DashboardNavItem[] {
  return sections.flatMap((section) => section.items);
}

function getUserInitials(user: CurrentUser | null): string {
  if (!user?.username) {
    return "OH";
  }

  const parts = user.username
    .split(/[._\-\s]+/)
    .map((part) => part.trim())
    .filter(Boolean);

  if (parts.length === 0) {
    return "OH";
  }

  return parts.slice(0, 2).map((part) => part[0]?.toUpperCase() ?? "").join("");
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
        "group flex items-center gap-3 rounded-2xl border px-3 py-3 text-sm transition",
        showLabels ? "justify-center px-0 2xl:justify-start 2xl:px-3" : "justify-center px-0",
        isActive
          ? "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--text-primary)] shadow-[var(--dashboard-shadow-soft)]"
          : "border-transparent text-[var(--text-secondary)] hover:border-[var(--border-subtle)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)]",
      ].join(" ")}
    >
      <span
        className={[
          "flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl border transition",
          isActive
            ? "border-[var(--border-strong)] bg-[var(--surface-panel)]"
            : "border-[var(--border-subtle)] bg-[var(--surface-panel)] group-hover:border-[var(--border-strong)]",
        ].join(" ")}
      >
        <Icon className="h-4.5 w-4.5" />
      </span>
      {showLabels ? (
        <span className="hidden min-w-0 2xl:block">
          <span className="block truncate font-medium">{item.label}</span>
          <span className="mt-0.5 block truncate text-xs text-[var(--text-tertiary)]">
            {item.description}
          </span>
        </span>
      ) : (
        <span className="sr-only">{item.label}</span>
      )}
    </Link>
  );
}

function MobileNavLink({ item, pathname }: { item: DashboardNavItem; pathname: string }) {
  const isActive = item.match(pathname);
  const Icon = item.icon;

  return (
    <Link
      href={item.href}
      className={[
        "inline-flex items-center gap-2 rounded-full border px-3 py-2 text-sm font-medium whitespace-nowrap transition",
        isActive
          ? "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--text-primary)]"
          : "border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]",
      ].join(" ")}
    >
      <Icon className="h-4 w-4" />
      <span>{item.label}</span>
    </Link>
  );
}

export function SidebarNav({
  sections,
  pathname,
  user,
  routeLabel,
  isCollapsed,
  onToggleCollapsed,
}: {
  sections: DashboardNavSection[];
  pathname: string;
  user: CurrentUser | null;
  routeLabel: string;
  isCollapsed: boolean;
  onToggleCollapsed: () => void;
}) {
  const mobileItems = flattenSections(sections);
  const showDesktopLabels = !isCollapsed;
  const desktopWidthClass = isCollapsed ? "2xl:w-24" : "2xl:w-72";
  const sectionLabelClass = showDesktopLabels ? "hidden px-3 text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)] 2xl:block" : "hidden";

  return (
    <>
      <div className="border-b border-[var(--border-subtle)] bg-[var(--surface-panel)] md:hidden">
        <div className="flex items-center justify-between gap-3 px-4 py-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              OpenHive
            </p>
            <p className="text-base font-semibold text-[var(--text-primary)]">Management Console</p>
          </div>
          <div className="rounded-full bg-[var(--accent-soft)] px-3 py-1 text-xs font-medium text-[var(--text-primary)]">
            {routeLabel}
          </div>
        </div>
        <nav aria-label="Mobile dashboard navigation" className="overflow-x-auto px-4 pb-4">
          <div className="flex gap-2">
            {mobileItems.map((item) => (
              <MobileNavLink key={item.href} item={item} pathname={pathname} />
            ))}
          </div>
        </nav>
      </div>

      <aside
        data-testid="sidebar-nav"
        data-sidebar-collapsed={isCollapsed ? "true" : "false"}
        className={[
          "hidden border-r border-[var(--border-subtle)] bg-[color:color-mix(in_srgb,var(--surface-panel)_90%,white_10%)] md:flex md:min-h-screen md:w-24 md:flex-col md:px-3 md:py-4",
          desktopWidthClass,
        ].join(" ")}
      >
        <div className={showDesktopLabels ? "flex items-center justify-between gap-3 px-2" : "flex justify-center"}>
          <div className="flex items-center gap-3 overflow-hidden">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-3xl border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] text-sm font-semibold text-[var(--text-primary)] shadow-[var(--dashboard-shadow-soft)]">
              {getUserInitials(user)}
            </div>
            {showDesktopLabels ? (
              <div className="hidden min-w-0 2xl:block">
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  OpenHive
                </p>
                <p className="truncate text-sm font-semibold text-[var(--text-primary)]">
                  Platform Console
                </p>
              </div>
            ) : null}
          </div>

          <button
            type="button"
            onClick={onToggleCollapsed}
            aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden h-10 w-10 items-center justify-center rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-secondary)] shadow-[var(--dashboard-shadow-soft)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] 2xl:inline-flex"
          >
            <svg
              viewBox="0 0 20 20"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.7"
              className={"h-4 w-4 transition-transform " + (isCollapsed ? "rotate-180" : "")}
              aria-hidden="true"
            >
              <path d="m12.75 4.5-5.5 5.5 5.5 5.5" />
            </svg>
          </button>
        </div>

        <nav aria-label="Dashboard navigation" className="mt-6 flex-1 space-y-6 overflow-y-auto pb-4">
          {sections.map((section) => (
            <div key={section.id} className="space-y-2">
              <p className={sectionLabelClass}>{section.label}</p>
              <div className="space-y-1.5">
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
      </aside>
    </>
  );
}
