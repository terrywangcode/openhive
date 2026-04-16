"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cx } from "@/components/ui/cx";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";

const TAB_LABELS = {
  en: {
    overview: "Overview",
    sessions: "Sessions",
    runs: "Runs",
    prompts: "Prompt Review",
    devTasks: "Dev Tasks",
    settings: "Project Settings",
    usage: "Usage",
    ariaLabel: "Project workspace sections",
  },
  "zh-CN": {
    overview: "概览",
    sessions: "会话",
    runs: "运行记录",
    prompts: "提示词评审",
    devTasks: "开发任务",
    settings: "项目设置",
    usage: "使用情况",
    ariaLabel: "项目工作区分区",
  },
} as const;

export function ProjectWorkspaceTabs({ projectId }: { projectId: string }) {
  const pathname = usePathname();
  const { language } = useDashboardLanguage();
  const labels = TAB_LABELS[language];
  const basePath = `/projects/${projectId}`;

  const tabs = [
    { label: labels.overview, href: basePath, active: pathname === basePath },
    { label: labels.sessions, href: `${basePath}/sessions`, active: pathname.startsWith(`${basePath}/sessions`) },
    { label: labels.runs, href: `${basePath}/runs`, active: pathname.startsWith(`${basePath}/runs`) },
    { label: labels.prompts, href: `${basePath}/prompts`, active: pathname.startsWith(`${basePath}/prompts`) },
    { label: labels.devTasks, href: `${basePath}/dev-tasks`, active: pathname.startsWith(`${basePath}/dev-tasks`) },
    { label: labels.settings, href: `${basePath}/settings`, active: pathname.startsWith(`${basePath}/settings`) },
    { label: labels.usage, href: `${basePath}/usage`, active: pathname.startsWith(`${basePath}/usage`) },
  ];

  return (
    <nav
      aria-label={labels.ariaLabel}
      className="sticky top-3 z-10 flex flex-wrap items-center gap-1.5 rounded-[1rem] border border-[var(--border-subtle)] bg-[color:rgba(250,250,248,0.88)] p-[5px] shadow-[0_10px_24px_rgba(16,24,18,0.04)] backdrop-blur-[10px]"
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
