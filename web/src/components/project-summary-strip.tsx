import type { ProjectDetail } from "@/types/api";

type ProjectWorkspaceProject = Pick<
  ProjectDetail,
  "project_id" | "status" | "pm_user_id" | "created_at" | "agents" | "scouts" | "recent_changes"
>;

const PROJECT_STATUS_LABEL: Record<ProjectDetail["status"], string> = {
  active: "Active",
  paused: "Paused",
  archived: "Archived",
};

const PROJECT_STATUS_STYLES: Record<ProjectDetail["status"], string> = {
  active: "border-[#dbe9e2] bg-[#edf5f1] text-[#114f3d]",
  paused: "border-[#eadfcf] bg-[#fdf8f0] text-[#8b5f1a]",
  archived: "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] text-[var(--text-secondary)]",
};

export function ProjectSummaryStrip({ project }: { project: ProjectWorkspaceProject }) {
  const keeper = project.agents.find((agent) => agent.agent_type === "keeper");
  const keeperLabel = keeper ? capitalize(keeper.status) : "Not configured";

  return (
    <div className="flex flex-wrap gap-2">
      <SummaryPill
        label="Status"
        value={PROJECT_STATUS_LABEL[project.status]}
        className={PROJECT_STATUS_STYLES[project.status]}
      />
      <SummaryPill label="PM" value={project.pm_user_id} />
      <SummaryPill label="Keeper" value={keeperLabel} helper={keeper?.agent_id} />
      <SummaryPill label="Scouts" value={String(project.scouts.length)} />
      <SummaryPill label="Recent changes" value={String(project.recent_changes.length)} />
      <SummaryPill label="Project ID" value={project.project_id} mono />
    </div>
  );
}

function SummaryPill({
  label,
  value,
  helper,
  mono = false,
  className,
}: {
  label: string;
  value: string;
  helper?: string;
  mono?: boolean;
  className?: string;
}) {
  return (
    <div
      className={[
        "inline-flex min-h-[34px] items-center gap-2 rounded-full border border-[var(--border-subtle)] bg-[#fbfbf9] px-[11px] py-[6px]",
        className,
      ]
        .filter(Boolean)
        .join(" ")}
    >
      <span className="text-[0.68rem] uppercase tracking-[0.06em] text-[var(--text-tertiary)]">{label}</span>
      <span className={mono ? "font-mono text-[0.82rem] font-semibold text-[var(--text-primary)]" : "text-[0.84rem] font-semibold text-[var(--text-primary)]"}>
        {value}
      </span>
      {helper ? <span className="text-[0.78rem] text-[var(--text-secondary)]">{helper}</span> : null}
    </div>
  );
}

function capitalize(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}
