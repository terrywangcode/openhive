"use client";

import type { ReactNode } from "react";
import { PageHeader } from "@/components/ui/page-header";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ProjectDetail } from "@/types/api";
import { ProjectSummaryStrip } from "./project-summary-strip";
import { ProjectWorkspaceTabs } from "./project-workspace-tabs";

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
  const { t } = useDashboardLanguage();

  return (
    <div className="space-y-4">
      <PageHeader
        kicker={t("workspace.kicker")}
        title={title}
        subtitle={subtitle}
        shellContextVisible
        actionsClassName="w-full justify-between sm:w-auto sm:justify-end"
        actions={actions}
      />
      <ProjectSummaryStrip project={project} />
      <ProjectWorkspaceTabs projectId={projectId} projectStatus={project.status} />
      {children}
    </div>
  );
}
