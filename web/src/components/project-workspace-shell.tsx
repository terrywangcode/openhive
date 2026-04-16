"use client";

import type { ReactNode } from "react";
import { PageHeader } from "@/components/ui/page-header";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ProjectDetail } from "@/types/api";
import { ProjectSummaryStrip } from "./project-summary-strip";
import { ProjectWorkspaceTabs } from "./project-workspace-tabs";

const COPY = {
  en: {
    kicker: "Project workspace",
  },
  "zh-CN": {
    kicker: "项目工作区",
  },
} as const;

export function ProjectWorkspaceShell({
  project,
  projectId,
  title,
  subtitle,
  actions,
  children,
}: {
  project: ProjectDetail;
  projectId: string;
  title: string;
  subtitle: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const { language } = useDashboardLanguage();
  const copy = COPY[language];

  return (
    <div className="space-y-4">
      <PageHeader
        kicker={copy.kicker}
        title={title}
        subtitle={subtitle}
        actions={actions}
      />
      <ProjectSummaryStrip project={project} />
      <ProjectWorkspaceTabs projectId={projectId} />
      {children}
    </div>
  );
}
