import { AgentStatusBadge } from "@/components/agent-status";
import { ActionLink } from "@/components/ui/action-link";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import type { ProjectSummary } from "@/types/api";

const PROJECT_STATUS_TONE: Record<ProjectSummary["status"], "success" | "warning" | "neutral"> = {
  active: "success",
  paused: "warning",
  archived: "neutral",
};

const FORAGER_STATUS_TONE: Record<NonNullable<ProjectSummary["forager_status"]>, "success" | "neutral" | "danger"> = {
  running: "success",
  stopped: "neutral",
  error: "danger",
};

export function ProjectOperationsTable({ projects }: { projects: ProjectSummary[] }) {
  const columns: DataTableColumn<ProjectSummary>[] = [
    {
      key: "project",
      header: "Project",
      width: "w-[28%] min-w-[16rem]",
      renderCell: (project) => (
        <DataCellText
          primary={project.project_name}
          secondary={`PM ${project.pm_user_id}`}
          primaryTruncate
          secondaryTruncate
        />
      ),
    },
    {
      key: "status",
      header: "Status",
      width: "w-[16%] min-w-[11rem]",
      renderCell: (project) => (
        <div className="space-y-2">
          <StatusBadge label={project.status} tone={PROJECT_STATUS_TONE[project.status]} />
          {project.forager_status ? (
            <StatusBadge label={`Forager ${project.forager_status}`} tone={FORAGER_STATUS_TONE[project.forager_status]} />
          ) : (
            <span className="text-xs text-[var(--text-tertiary)]">Forager not configured</span>
          )}
        </div>
      ),
    },
    {
      key: "agents",
      header: "Agents",
      width: "w-[18%] min-w-[12rem]",
      renderCell: (project) => (
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <span className="text-xs font-medium uppercase tracking-[0.16em] text-[var(--text-tertiary)]">Keeper</span>
            <AgentStatusBadge status={project.keeper_status} />
          </div>
          <p className="text-xs text-[var(--text-secondary)]">{project.scout_count} scout{project.scout_count === 1 ? "" : "s"}</p>
        </div>
      ),
    },
    {
      key: "signals",
      header: "Signals",
      width: "w-[18%] min-w-[12rem]",
      renderCell: (project) => (
        <DataCellText
          primary={`${project.today_negative_count ?? 0} negative today`}
          secondary={`${project.pending_feedback_count ?? 0} pending feedback`}
        />
      ),
    },
    {
      key: "created",
      header: "Created",
      width: "w-[10%] min-w-[9rem]",
      renderCell: (project) => (
        <DataCellText primary={new Date(project.created_at).toLocaleDateString()} secondary={project.project_id} secondaryMono secondaryTruncate />
      ),
    },
    {
      key: "actions",
      header: "Actions",
      align: "right",
      width: "w-[10%] min-w-[11rem]",
      renderCell: (project) => (
        <div className="flex flex-col items-end gap-2">
          <ActionLink href={`/projects/${project.project_id}`}>Open workspace</ActionLink>
          <ActionLink href={`/projects/${project.project_id}/local-chat`}>Local Chat</ActionLink>
        </div>
      ),
    },
  ];

  return (
    <DataTable
      ariaLabel="Projects list"
      columns={columns}
      rows={projects}
      getRowKey={(project) => project.project_id}
    />
  );
}
