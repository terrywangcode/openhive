import type { ReactNode } from "react";
import { ActionLink } from "@/components/ui/action-link";
import { PageHeader } from "@/components/ui/page-header";
import type { ProjectDetail } from "@/types/api";
import { ProjectSummaryStrip } from "./project-summary-strip";
import { ProjectWorkspaceTabs } from "./project-workspace-tabs";

export function ProjectWorkspaceShell({
  project,
  title,
  subtitle,
  actions,
  children,
}: {
  project: ProjectDetail;
  title: string;
  subtitle: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="space-y-6">
      <ActionLink href="/projects" variant="subtle">
        Back to Projects
      </ActionLink>
      <PageHeader
        kicker="Project Workspace"
        title={title}
        subtitle={subtitle}
        actions={actions}
      />
      <ProjectSummaryStrip project={project} />
      <ProjectWorkspaceTabs projectId={project.project_id} />
      {children}
    </div>
  );
}
