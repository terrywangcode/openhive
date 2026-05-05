"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cx } from "@/components/ui/cx";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ProjectDetail } from "@/types/api";

export function ProjectWorkspaceTabs({
  projectId,
  projectStatus = "active",
}: {
  projectId: string;
  projectStatus?: ProjectDetail["status"];
}) {
  const pathname = usePathname();
  const { t } = useDashboardLanguage();
  const basePath = `/projects/${projectId}`;

  const archived = projectStatus === "archived";

  const sections = [
    {
      label: t("workspace.group.workflows"),
      items: [
        { label: t("workspace.tabs.overview"), href: basePath, active: pathname === basePath },
        ...(!archived
          ? [{ label: t("workspace.tabs.localChat"), href: `${basePath}/local-chat`, active: pathname.startsWith(`${basePath}/local-chat`) }]
          : []),
      ],
    },
    {
      label: t("workspace.group.observe"),
      items: [
        { label: t("workspace.tabs.sessions"), href: `${basePath}/sessions`, active: pathname.startsWith(`${basePath}/sessions`) },
        { label: t("workspace.tabs.runs"), href: `${basePath}/runs`, active: pathname.startsWith(`${basePath}/runs`) },
        { label: t("workspace.tabs.monitoring"), href: `${basePath}/usage`, active: pathname.startsWith(`${basePath}/usage`) },
      ],
    },
    ...(!archived
      ? [{
        label: t("workspace.group.govern"),
        items: [
          { label: t("workspace.tabs.exceptions"), href: `${basePath}/action-inbox`, active: pathname.startsWith(`${basePath}/action-inbox`) || pathname.startsWith(`${basePath}/exceptions`) },
          { label: t("workspace.tabs.prompts"), href: `${basePath}/skill-evolution`, active: pathname.startsWith(`${basePath}/skill-evolution`) || pathname.startsWith(`${basePath}/prompts`) },
          { label: t("workspace.tabs.devTasks"), href: `${basePath}/work-runs`, active: pathname.startsWith(`${basePath}/work-runs`) || pathname.startsWith(`${basePath}/dev-tasks`) },
          { label: t("workspace.tabs.audit"), href: `/audit?scope=project&projectId=${encodeURIComponent(projectId)}`, active: false },
        ],
      }]
      : []),
    {
      label: t("workspace.group.configure"),
      items: [
        { label: t("workspace.tabs.settings"), href: `${basePath}/settings`, active: pathname.startsWith(`${basePath}/settings`) },
      ],
    },
  ];

  return (
    <nav
      aria-label={t("workspace.tabs.ariaLabel")}
      className="z-10 grid gap-3 rounded-[1rem] border border-[var(--border-subtle)] bg-[color:rgba(250,250,248,0.88)] p-3 shadow-[0_10px_24px_rgba(16,24,18,0.04)] backdrop-blur-[10px] lg:sticky lg:top-3 lg:grid-cols-4"
    >
      {sections.map((section) => (
        <div key={section.label} className="space-y-2">
          <p className="px-1 text-[0.68rem] font-semibold uppercase tracking-[0.12em] text-[var(--text-tertiary)]">
            {section.label}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {section.items.map((tab) => (
              <Link
                key={tab.href}
                href={tab.href}
                aria-current={tab.active ? "page" : undefined}
                className={cx(
                  "inline-flex h-11 cursor-pointer items-center justify-center whitespace-nowrap rounded-full border px-3 text-[0.84rem] leading-[1.2] font-medium transition md:h-8 md:px-[10px]",
                  tab.active
                    ? "border-[#d7dbd4] bg-white text-[var(--text-primary)] shadow-[0_4px_12px_rgba(20,24,22,0.05)]"
                    : "border-[var(--border-subtle)] bg-transparent text-[var(--text-secondary)] hover:border-[#d9ddd6] hover:bg-[#f3f5f1] hover:text-[var(--text-primary)] hover:[transform:translateY(-1px)]",
                )}
              >
                {tab.label}
              </Link>
            ))}
          </div>
        </div>
      ))}
    </nav>
  );
}
