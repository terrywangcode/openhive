import type { ReactNode } from "react";
import { PageHeader } from "@/components/ui/page-header";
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
  return (
    <div className="space-y-4">
      <PageHeader
        kicker="Project workspace"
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
