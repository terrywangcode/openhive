"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cx } from "@/components/ui/cx";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";

export function ProjectWorkspaceTabs({ projectId }: { projectId: string }) {
  const pathname = usePathname();
  const { t } = useDashboardLanguage();
  const basePath = `/projects/${projectId}`;

  const tabs = [
    { label: t("workspace.tabs.overview"), href: basePath, active: pathname === basePath },
    { label: t("workspace.tabs.sessions"), href: `${basePath}/sessions`, active: pathname.startsWith(`${basePath}/sessions`) },
    { label: t("workspace.tabs.runs"), href: `${basePath}/runs`, active: pathname.startsWith(`${basePath}/runs`) },
    { label: t("workspace.tabs.prompts"), href: `${basePath}/prompts`, active: pathname.startsWith(`${basePath}/prompts`) },
    { label: t("workspace.tabs.devTasks"), href: `${basePath}/dev-tasks`, active: pathname.startsWith(`${basePath}/dev-tasks`) },
    { label: t("workspace.tabs.settings"), href: `${basePath}/settings`, active: pathname.startsWith(`${basePath}/settings`) },
    { label: t("workspace.tabs.usage"), href: `${basePath}/usage`, active: pathname.startsWith(`${basePath}/usage`) },
  ];

  return (
    <nav
      aria-label={t("workspace.tabs.ariaLabel")}
      className="z-10 flex flex-wrap items-center gap-1.5 rounded-[1rem] border border-[var(--border-subtle)] bg-[color:rgba(250,250,248,0.88)] p-[5px] shadow-[0_10px_24px_rgba(16,24,18,0.04)] backdrop-blur-[10px] lg:sticky lg:top-3"
    >
      {tabs.map((tab) => (
        <Link
          key={tab.href}
          href={tab.href}
          aria-current={tab.active ? "page" : undefined}
          className={cx(
            "inline-flex h-8 cursor-pointer items-center justify-center whitespace-nowrap rounded-full border px-[10px] text-[0.84rem] leading-[1.2] font-medium transition",
            tab.active
              ? "border-[#d7dbd4] bg-white text-[var(--text-primary)] shadow-[0_4px_12px_rgba(20,24,22,0.05)]"
              : "border-[var(--border-subtle)] bg-transparent text-[var(--text-secondary)] hover:border-[#d9ddd6] hover:bg-[#f3f5f1] hover:text-[var(--text-primary)] hover:[transform:translateY(-1px)]",
          )}
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
