"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import {
  getDashboardNavSections,
  getRouteContext,
  isAuthenticationRoute,
} from "@/components/navbar";
import { useAuth } from "@/lib/auth-context";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { PageCanvas } from "./page-canvas";
import { PlatformAppbar } from "./platform-appbar";
import { SidebarNav } from "./sidebar-nav";

const SIDEBAR_PREFERENCE_KEY = "openhive.dashboard.sidebar.collapsed";

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? "/";
  const { user, isLoading, logout } = useAuth();
  const { language } = useDashboardLanguage();
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [hasLoadedPreference, setHasLoadedPreference] = useState(false);

  useEffect(() => {
    try {
      const storedValue = window.localStorage.getItem(SIDEBAR_PREFERENCE_KEY);
      if (storedValue === "true") {
        setIsCollapsed(true);
      }
    } catch {
      // Ignore storage access failures and fall back to the default shell width.
    } finally {
      setHasLoadedPreference(true);
    }
  }, []);

  useEffect(() => {
    if (!hasLoadedPreference) {
      return;
    }

    try {
      window.localStorage.setItem(SIDEBAR_PREFERENCE_KEY, String(isCollapsed));
    } catch {
      // Ignore storage access failures so navigation remains functional.
    }
  }, [hasLoadedPreference, isCollapsed]);

  const navSections = useMemo(() => getDashboardNavSections(user, language), [language, user]);
  const routeContext = useMemo(() => getRouteContext(pathname, language), [language, pathname]);

  if (isAuthenticationRoute(pathname)) {
    return <main className="flex-1">{children}</main>;
  }

  return (
    <div data-testid="dashboard-shell" className="min-h-screen bg-[var(--surface-app)] text-[var(--text-primary)]">
      <div className="flex min-h-screen w-full flex-col md:flex-row">
        <SidebarNav
          sections={navSections}
          pathname={pathname}
          user={user}
          routeContext={routeContext}
          isCollapsed={isCollapsed}
          isLoading={isLoading}
          onToggleCollapsed={() => setIsCollapsed((currentValue) => !currentValue)}
          onLogout={logout}
        />

        <div className="flex min-h-screen min-w-0 flex-1 flex-col">
          <PlatformAppbar
            routeContext={routeContext}
            user={user}
            isLoading={isLoading}
            onLogout={logout}
          />
          <PageCanvas routeContext={routeContext}>{children}</PageCanvas>
        </div>
      </div>
    </div>
  );
}
