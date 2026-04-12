"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cx } from "@/components/ui/cx";

export function ProjectWorkspaceTabs({ projectId }: { projectId: string }) {
  const pathname = usePathname();
  const basePath = `/projects/${projectId}`;

  const tabs = [
    { label: "Overview", href: basePath, active: pathname === basePath },
    { label: "Sessions", href: `${basePath}/sessions`, active: pathname.startsWith(`${basePath}/sessions`) },
    { label: "Runs", href: `${basePath}/runs`, active: pathname.startsWith(`${basePath}/runs`) },
    { label: "Prompt Review", href: `${basePath}/prompts`, active: pathname.startsWith(`${basePath}/prompts`) },
    { label: "Project Settings", href: `${basePath}/settings`, active: pathname.startsWith(`${basePath}/settings`) },
    { label: "Usage", href: `${basePath}/usage`, active: pathname.startsWith(`${basePath}/usage`) },
  ];

  return (
    <nav
      aria-label="Project workspace sections"
      className="flex flex-wrap items-center gap-2 rounded-[1.25rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-2 shadow-[var(--dashboard-shadow-soft)]"
    >
      {tabs.map((tab) => (
        <Link
          key={tab.href}
          href={tab.href}
          aria-current={tab.active ? "page" : undefined}
          className={cx(
            "rounded-[0.95rem] px-3 py-2 text-sm font-medium transition",
            tab.active
              ? "bg-[var(--text-primary)] text-white"
              : "text-[var(--text-secondary)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)]",
          )}
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
