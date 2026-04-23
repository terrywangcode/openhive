"use client";

import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ProjectDetail } from "@/types/api";

type ProjectWorkspaceProject = Pick<
  ProjectDetail,
  "project_id" | "status" | "pm_user_id" | "created_at" | "agents" | "scouts" | "recent_changes"
>;

const PROJECT_STATUS_STYLES: Record<ProjectDetail["status"], string> = {
  active: "border-[#dbe9e2] bg-[#edf5f1] text-[#114f3d]",
  paused: "border-[#eadfcf] bg-[#fdf8f0] text-[#8b5f1a]",
  archived: "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] text-[var(--text-secondary)]",
};

export function ProjectSummaryStrip({ project }: { project: ProjectWorkspaceProject }) {
  const { t } = useDashboardLanguage();
  const keeper = project.agents.find((agent) => agent.agent_type === "keeper");
  const keeperLabel = keeper ? formatProjectStatusLabel(keeper.status, t) : t("projectCommon.notConfigured");
  const projectStatusLabel = {
    active: t("projectCommon.projectStatus.active"),
    paused: t("projectCommon.projectStatus.paused"),
    archived: t("projectCommon.projectStatus.archived"),
  };

  return (
    <div className="flex flex-wrap gap-2">
      <SummaryPill
        label={t("projectCommon.labels.status")}
        value={projectStatusLabel[project.status]}
        className={PROJECT_STATUS_STYLES[project.status]}
      />
      <SummaryPill label={t("projectCommon.labels.pm")} value={project.pm_user_id} />
      <SummaryPill label={t("projectCommon.labels.keeper")} value={keeperLabel} helper={keeper?.agent_id} />
      <SummaryPill label={t("projectCommon.labels.scouts")} value={String(project.scouts.length)} />
      <SummaryPill label={t("projectCommon.labels.recentChanges")} value={String(project.recent_changes.length)} />
      <SummaryPill label={t("projectCommon.labels.projectId")} value={project.project_id} mono />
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
        "inline-flex min-h-[34px] max-w-full flex-wrap items-center gap-2 rounded-full border border-[var(--border-subtle)] bg-[#fbfbf9] px-[11px] py-[6px]",
        className,
      ]
        .filter(Boolean)
        .join(" ")}
    >
      <span className="text-[0.68rem] uppercase tracking-[0.06em] text-[var(--text-tertiary)]">{label}</span>
      <span className={mono ? "max-w-full [overflow-wrap:anywhere] font-mono text-[0.82rem] font-semibold text-[var(--text-primary)]" : "max-w-full [overflow-wrap:anywhere] text-[0.84rem] font-semibold text-[var(--text-primary)]"}>
        {value}
      </span>
      {helper ? <span className="max-w-full [overflow-wrap:anywhere] text-[0.78rem] text-[var(--text-secondary)]">{helper}</span> : null}
    </div>
  );
}

function formatProjectStatusLabel(
  status: ProjectDetail["status"] | ProjectDetail["agents"][number]["status"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<string, string> = {
    active: t("projectCommon.projectStatus.active"),
    paused: t("projectCommon.projectStatus.paused"),
    archived: t("projectCommon.projectStatus.archived"),
    idle: t("projectCommon.agentStatus.idle"),
    error: t("projectCommon.agentStatus.error"),
    stopped: t("projectCommon.agentStatus.stopped"),
  };

  return labels[status] ?? status;
}
