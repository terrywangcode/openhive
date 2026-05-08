import type { CurrentUser } from "@/types/api";
import type { ComponentType, SVGProps } from "react";
import {
  translateDashboardText,
  type DashboardLanguageCode,
  type DashboardTranslationKey,
} from "@/lib/dashboard-language";

export type DashboardIcon = ComponentType<SVGProps<SVGSVGElement>>;

export type DashboardNavItem = {
  href: string;
  label: string;
  description: string;
  adminOnly?: boolean;
  count?: string;
  icon: DashboardIcon;
  match: (pathname: string) => boolean;
};

export type DashboardNavSection = {
  id: string;
  label: string;
  items: DashboardNavItem[];
};

export type DashboardRouteContext = {
  label: string;
  subtitle: string;
  parentLabel?: string;
  parentHref?: string;
  projectId?: string;
  projectHref?: string;
};

type DashboardNavItemDefinition = Omit<DashboardNavItem, "label" | "description"> & {
  labelKey: DashboardTranslationKey;
  descriptionKey: DashboardTranslationKey;
};

type DashboardNavSectionDefinition = Omit<DashboardNavSection, "label" | "items"> & {
  labelKey: DashboardTranslationKey;
  items: DashboardNavItemDefinition[];
};

function FolderIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true" {...props}>
      <path d="M2.5 5.5a2 2 0 0 1 2-2H8l1.5 1.75h6a2 2 0 0 1 2 2v7.25a2 2 0 0 1-2 2h-11a2 2 0 0 1-2-2z" />
    </svg>
  );
}

function ChartIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true" {...props}>
      <path d="M3.5 15.5h13" />
      <path d="M6 13V9.5" />
      <path d="M10 13V6.5" />
      <path d="M14 13V4.5" />
    </svg>
  );
}

function AuditIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true" {...props}>
      <path d="M5 3.5h10a1.5 1.5 0 0 1 1.5 1.5v10A1.5 1.5 0 0 1 15 16.5H5A1.5 1.5 0 0 1 3.5 15V5A1.5 1.5 0 0 1 5 3.5z" />
      <path d="M6.5 7.25h7" />
      <path d="M6.5 10h7" />
      <path d="M6.5 12.75h4.5" />
    </svg>
  );
}

function SettingsIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true" {...props}>
      <path d="M10 3.5v2.25" />
      <path d="M10 14.25v2.25" />
      <path d="M3.5 10h2.25" />
      <path d="M14.25 10h2.25" />
      <path d="m5.4 5.4 1.6 1.6" />
      <path d="m13 13 1.6 1.6" />
      <path d="m14.6 5.4-1.6 1.6" />
      <path d="M7 13 5.4 14.6" />
      <circle cx="10" cy="10" r="3" />
    </svg>
  );
}

function ShieldIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true" {...props}>
      <path d="M10 2.75 15.5 5v4.25c0 3.15-1.85 5.99-5.5 8-3.65-2.01-5.5-4.85-5.5-8V5z" />
      <path d="m7.9 10 1.5 1.5L12.6 8.3" />
    </svg>
  );
}

function UsersIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true" {...props}>
      <circle cx="7" cy="7" r="2.25" />
      <path d="M3.75 14.5c.7-2 2.2-3 4.25-3s3.55 1 4.25 3" />
      <circle cx="14.25" cy="7.25" r="1.75" />
      <path d="M12.75 14.5c.45-1.25 1.45-2.05 2.9-2.35" />
    </svg>
  );
}

function TerminalIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true" {...props}>
      <rect x="3" y="4" width="14" height="12" rx="2" />
      <path d="m6.25 8.25 2 1.75-2 1.75" />
      <path d="M10.25 12.25h3.5" />
    </svg>
  );
}

function SparkIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true" {...props}>
      <path d="m10 2.75 1.1 3.35 3.4 1.15-3.4 1.1L10 11.75l-1.1-3.4-3.4-1.1 3.4-1.15z" />
      <path d="m14.25 11.5.65 1.95 1.85.65-1.85.6-.65 1.95-.6-1.95-1.9-.6 1.9-.65z" />
      <path d="m5.5 11.5.55 1.6 1.7.55-1.7.55-.55 1.65-.55-1.65-1.7-.55 1.7-.55z" />
    </svg>
  );
}

function ExtensionIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true" {...props}>
      <path d="M7.25 4.5h2.1a.9.9 0 0 1 .9.9v1.1h1.4a.9.9 0 0 1 .9.9v1.35h1.1a.9.9 0 0 1 .9.9v2.1a.9.9 0 0 1-.9.9h-1.1v1.35a.9.9 0 0 1-.9.9h-1.4v1.1a.9.9 0 0 1-.9.9h-2.1a.9.9 0 0 1-.9-.9v-1.1h-1.4a.9.9 0 0 1-.9-.9v-2.1a.9.9 0 0 1 .9-.9h1.4V9.65h-1.1a.9.9 0 0 1-.9-.9v-2.1a.9.9 0 0 1 .9-.9h1.1V5.4a.9.9 0 0 1 .9-.9z" />
    </svg>
  );
}

const NAV_SECTIONS: DashboardNavSectionDefinition[] = [
  {
    id: "operate",
    labelKey: "app.operate",
    items: [
      {
        href: "/projects",
        labelKey: "route.projects",
        descriptionKey: "route.projectsSubtitle",
        icon: FolderIcon,
        match: (pathname) => pathname === "/projects" || pathname.startsWith("/projects/"),
      },
      {
        href: "/usage",
        labelKey: "route.usage",
        descriptionKey: "route.usageSubtitle",
        icon: ChartIcon,
        match: (pathname) => pathname === "/usage" || pathname.startsWith("/usage/"),
      },
      {
        href: "/audit",
        labelKey: "route.audit",
        descriptionKey: "route.auditSubtitle",
        icon: AuditIcon,
        match: (pathname) => pathname === "/audit" || pathname.startsWith("/audit/"),
      },
    ],
  },
  {
    id: "manage",
    labelKey: "app.manage",
    items: [
      {
        href: "/settings",
        labelKey: "route.settings",
        descriptionKey: "route.settingsSubtitle",
        icon: SettingsIcon,
        match: (pathname) => pathname === "/settings" || pathname.startsWith("/settings/"),
      },
      {
        href: "/extensions",
        labelKey: "route.extensions",
        descriptionKey: "route.extensionsSubtitle",
        icon: ExtensionIcon,
        match: (pathname) => pathname === "/extensions" || pathname.startsWith("/extensions/"),
      },
    ],
  },
  {
    id: "admin",
    labelKey: "app.admin",
    items: [
      {
        href: "/admin",
        labelKey: "route.admin",
        descriptionKey: "route.adminSubtitle",
        icon: ShieldIcon,
        adminOnly: true,
        match: (pathname) => pathname === "/admin",
      },
      {
        href: "/admin/access",
        labelKey: "route.adminAccess",
        descriptionKey: "route.adminAccessSubtitle",
        icon: UsersIcon,
        adminOnly: true,
        match: (pathname) => pathname === "/admin/access" || pathname.startsWith("/admin/access/"),
      },
      {
        href: "/admin/platform",
        labelKey: "route.adminPlatform",
        descriptionKey: "route.adminPlatformSubtitle",
        icon: TerminalIcon,
        adminOnly: true,
        match: (pathname) => pathname === "/admin/platform" || pathname.startsWith("/admin/platform/"),
      },
      {
        href: "/admin/ai",
        labelKey: "route.adminAi",
        descriptionKey: "route.adminAiSubtitle",
        icon: SparkIcon,
        adminOnly: true,
        match: (pathname) => pathname === "/admin/ai" || pathname.startsWith("/admin/ai/"),
      },
      {
        href: "/admin/skill-governance",
        labelKey: "route.adminSkillGovernance",
        descriptionKey: "route.adminSkillGovernanceSubtitle",
        icon: ShieldIcon,
        adminOnly: true,
        match: (pathname) => pathname === "/admin/skill-governance" || pathname.startsWith("/admin/skill-governance/"),
      },
    ],
  },
];

export function getDashboardNavSections(
  user: CurrentUser | null,
  language: DashboardLanguageCode = "en",
): DashboardNavSection[] {
  const isAdmin = user?.role === "admin";

  return NAV_SECTIONS.map((section) => ({
    ...section,
    label: translateDashboardText(language, section.labelKey),
    items: section.items
      .filter((item) => !item.adminOnly || isAdmin)
      .map((item) => ({
        ...item,
        label: translateDashboardText(language, item.labelKey),
        description: translateDashboardText(language, item.descriptionKey),
        count: item.href === "/projects" && user ? String(user.projects.length) : item.count,
      })),
  })).filter((section) => section.items.length > 0);
}

export function isAuthenticationRoute(pathname: string): boolean {
  return pathname === "/login" || pathname === "/activate" || pathname.startsWith("/activate/");
}

export function getRouteContext(
  pathname: string,
  language: DashboardLanguageCode = "en",
): DashboardRouteContext {
  const projectMatch = pathname.match(/^\/projects\/([^/]+)(?:\/|$)/);
  const projectId = projectMatch?.[1];
  const projectHref = projectId ? `/projects/${projectId}` : undefined;
  const parentContext = projectId
    ? {
        parentLabel: translateDashboardText(language, "route.projects"),
        parentHref: "/projects",
        projectId,
        projectHref,
      }
    : {};

  if (projectId && pathname === projectHref) {
    return {
      label: projectId,
      subtitle: translateDashboardText(language, "projectOverview.page.subtitle"),
      ...parentContext,
    };
  }
  if (pathname.startsWith("/projects/") && pathname.includes("/local-chat")) {
    return {
      label: translateDashboardText(language, "workspace.tabs.localChat"),
      subtitle: translateDashboardText(language, "localChat.page.subtitle"),
      ...parentContext,
    };
  }
  if (pathname.startsWith("/projects/") && pathname.includes("/sessions")) {
    return {
      label: translateDashboardText(language, "workspace.tabs.sessions"),
      subtitle: translateDashboardText(language, "projectSessions.page.defaultSubtitle"),
      ...parentContext,
    };
  }
  if (pathname.startsWith("/projects/") && pathname.includes("/action-inbox")) {
    return {
      label: translateDashboardText(language, "workspace.tabs.exceptions"),
      subtitle: translateDashboardText(language, "exceptions.page.subtitle"),
      ...parentContext,
    };
  }
  if (pathname.startsWith("/projects/") && (pathname.includes("/skill-evolution") || pathname.includes("/prompts"))) {
    return {
      label: translateDashboardText(language, "workspace.tabs.prompts"),
      subtitle: translateDashboardText(language, "promptReview.page.subtitle"),
      ...parentContext,
    };
  }
  if (pathname.startsWith("/projects/") && (pathname.includes("/work-runs") || pathname.includes("/dev-tasks"))) {
    return {
      label: translateDashboardText(language, "workspace.tabs.devTasks"),
      subtitle: translateDashboardText(language, "devTasks.page.subtitle"),
      ...parentContext,
    };
  }
  if (pathname.startsWith("/projects/") && pathname.includes("/runs")) {
    return {
      label: translateDashboardText(language, "workspace.tabs.runs"),
      subtitle: translateDashboardText(language, "projectRuns.page.defaultSubtitle"),
      ...parentContext,
    };
  }
  if (pathname.startsWith("/projects/") && pathname.includes("/settings")) {
    return {
      label: translateDashboardText(language, "workspace.tabs.settings"),
      subtitle: translateDashboardText(language, "projectSettings.page.subtitle"),
      ...parentContext,
    };
  }
  if (pathname.startsWith("/projects/") && pathname.includes("/usage")) {
    return {
      label: translateDashboardText(language, "workspace.tabs.monitoring"),
      subtitle: translateDashboardText(language, "projectUsage.subtitle"),
      ...parentContext,
    };
  }
  if (pathname.startsWith("/projects/")) {
    return {
      label: translateDashboardText(language, "route.projectWorkspace"),
      subtitle: translateDashboardText(language, "route.projectWorkspaceSubtitle"),
      ...parentContext,
    };
  }
  if (pathname.startsWith("/projects")) {
    return {
      label: translateDashboardText(language, "route.projects"),
      subtitle: translateDashboardText(language, "route.projectsSubtitle"),
    };
  }
  if (pathname.startsWith("/extensions")) {
    return {
      label: translateDashboardText(language, "route.extensions"),
      subtitle: translateDashboardText(language, "route.extensionsSubtitle"),
    };
  }
  if (pathname.startsWith("/usage")) {
    return {
      label: translateDashboardText(language, "route.usage"),
      subtitle: translateDashboardText(language, "route.usageSubtitle"),
    };
  }
  if (pathname.startsWith("/audit")) {
    return {
      label: translateDashboardText(language, "route.audit"),
      subtitle: translateDashboardText(language, "route.auditSubtitle"),
    };
  }
  if (pathname.startsWith("/settings")) {
    return {
      label: translateDashboardText(language, "route.settings"),
      subtitle: translateDashboardText(language, "route.settingsSubtitle"),
    };
  }
  if (pathname.startsWith("/admin/access")) {
    return {
      label: translateDashboardText(language, "route.adminAccess"),
      subtitle: translateDashboardText(language, "route.adminAccessSubtitle"),
      parentLabel: translateDashboardText(language, "route.admin"),
      parentHref: "/admin",
    };
  }
  if (pathname.startsWith("/admin/platform")) {
    return {
      label: translateDashboardText(language, "route.adminPlatform"),
      subtitle: translateDashboardText(language, "route.adminPlatformSubtitle"),
      parentLabel: translateDashboardText(language, "route.admin"),
      parentHref: "/admin",
    };
  }
  if (pathname.startsWith("/admin/ai")) {
    return {
      label: translateDashboardText(language, "route.adminAi"),
      subtitle: translateDashboardText(language, "route.adminAiSubtitle"),
      parentLabel: translateDashboardText(language, "route.admin"),
      parentHref: "/admin",
    };
  }
  if (pathname.startsWith("/admin/skill-governance")) {
    return {
      label: translateDashboardText(language, "route.adminSkillGovernance"),
      subtitle: translateDashboardText(language, "route.adminSkillGovernanceSubtitle"),
      parentLabel: translateDashboardText(language, "route.admin"),
      parentHref: "/admin",
    };
  }
  if (pathname.startsWith("/admin")) {
    return {
      label: translateDashboardText(language, "route.admin"),
      subtitle: translateDashboardText(language, "route.adminSubtitle"),
    };
  }
  return {
    label: translateDashboardText(language, "route.dashboard"),
    subtitle: translateDashboardText(language, "route.dashboardSubtitle"),
  };
}
