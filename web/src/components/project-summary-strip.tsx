import type { ReactNode } from "react";
import { AgentStatusBadge } from "@/components/agent-status";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import type { ProjectDetail } from "@/types/api";

type ProjectWorkspaceProject = Pick<
  ProjectDetail,
  "project_id" | "status" | "pm_user_id" | "created_at" | "agents" | "scouts" | "recent_changes"
>;

const PROJECT_STATUS_TONE: Record<ProjectDetail["status"], "success" | "warning" | "neutral"> = {
  active: "success",
  paused: "warning",
  archived: "neutral",
};

export function ProjectSummaryStrip({ project }: { project: ProjectWorkspaceProject }) {
  const keeper = project.agents.find((agent) => agent.agent_type === "keeper");

  return (
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
      <SummaryCard
        label="Workspace"
        value={<StatusBadge label={project.status} tone={PROJECT_STATUS_TONE[project.status]} />}
        helper={`PM ${project.pm_user_id}`}
      />
      <SummaryCard
        label="Keeper"
        value={keeper ? <AgentStatusBadge status={keeper.status} /> : "Not configured"}
        helper={keeper?.agent_id ?? "No Keeper agent loaded"}
      />
      <SummaryCard
        label="Scouts"
        value={String(project.scouts.length)}
        helper={`${project.scouts.length} configured group${project.scouts.length === 1 ? "" : "s"}`}
      />
      <SummaryCard
        label="Recent changes"
        value={String(project.recent_changes.length)}
        helper="Latest project-scoped review items"
      />
      <SummaryCard
        label="Created"
        value={new Date(project.created_at).toLocaleDateString()}
        helper={project.project_id}
      />
    </div>
  );
}

function SummaryCard({
  label,
  value,
  helper,
}: {
  label: string;
  value: ReactNode;
  helper: string;
}) {
  return (
    <Surface tone="muted" padding="compact" className="space-y-2 shadow-none">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</p>
      <div className="text-sm font-semibold text-[var(--text-primary)]">{value}</div>
      <p className="text-xs text-[var(--text-secondary)]">{helper}</p>
    </Surface>
  );
}
