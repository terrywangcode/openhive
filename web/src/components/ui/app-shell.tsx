"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import {
  getDashboardNavSections,
  getRouteContext,
  isAuthenticationRoute,
} from "@/components/navbar";
import { useAuth } from "@/lib/auth-context";
import {
  DASHBOARD_LANGUAGE_CHANGED_EVENT,
  applyDashboardLanguageToDocument,
  readDashboardLanguagePreference,
  resolveDashboardLanguage,
} from "@/lib/dashboard-language";
import { PageCanvas } from "./page-canvas";
import { PlatformAppbar } from "./platform-appbar";
import { SidebarNav } from "./sidebar-nav";

const SIDEBAR_PREFERENCE_KEY = "openhive.dashboard.sidebar.collapsed";

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? "/";
  const { user, isLoading, logout } = useAuth();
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

  useEffect(() => {
    const syncLanguagePreference = () => {
      try {
        const preference = readDashboardLanguagePreference(window.localStorage);
        const resolved = resolveDashboardLanguage(preference, window.navigator.languages);
        applyDashboardLanguageToDocument(document.documentElement, resolved);
      } catch {
        // Ignore browser storage and document access failures so shell rendering stays resilient.
      }
    };

    syncLanguagePreference();
    window.addEventListener("storage", syncLanguagePreference);
    window.addEventListener(DASHBOARD_LANGUAGE_CHANGED_EVENT, syncLanguagePreference as EventListener);

    return () => {
      window.removeEventListener("storage", syncLanguagePreference);
      window.removeEventListener(DASHBOARD_LANGUAGE_CHANGED_EVENT, syncLanguagePreference as EventListener);
    };
  }, []);

  const navSections = useMemo(() => getDashboardNavSections(user), [user]);
  const routeContext = useMemo(() => getRouteContext(pathname), [pathname]);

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
          routeLabel={routeContext.label}
          isCollapsed={isCollapsed}
          onToggleCollapsed={() => setIsCollapsed((currentValue) => !currentValue)}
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
