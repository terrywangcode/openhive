"use client";

import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ProjectDetail } from "@/types/api";

type ProjectWorkspaceProject = Pick<
  ProjectDetail,
  "project_id" | "status" | "pm_user_id" | "created_at" | "agents" | "scouts" | "recent_changes"
>;

const PROJECT_STATUS_LABEL = {
  en: {
    active: "Active",
    paused: "Paused",
    archived: "Archived",
    notConfigured: "Not configured",
    status: "Status",
    pm: "PM",
    keeper: "Keeper",
    scouts: "Scouts",
    recentChanges: "Recent changes",
    projectId: "Project ID",
  },
  "zh-CN": {
    active: "活跃",
    paused: "暂停",
    archived: "已归档",
    notConfigured: "未配置",
    status: "状态",
    pm: "PM",
    keeper: "Keeper",
    scouts: "Scout",
    recentChanges: "最近变更",
    projectId: "项目 ID",
  },
} as const;

const PROJECT_STATUS_STYLES: Record<ProjectDetail["status"], string> = {
  active: "border-[#dbe9e2] bg-[#edf5f1] text-[#114f3d]",
  paused: "border-[#eadfcf] bg-[#fdf8f0] text-[#8b5f1a]",
  archived: "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] text-[var(--text-secondary)]",
};

export function ProjectSummaryStrip({ project }: { project: ProjectWorkspaceProject }) {
  const { language } = useDashboardLanguage();
  const labels = PROJECT_STATUS_LABEL[language];
  const keeper = project.agents.find((agent) => agent.agent_type === "keeper");
  const keeperLabel = keeper ? capitalize(keeper.status, language) : labels.notConfigured;
  const projectStatusLabel = {
    active: labels.active,
    paused: labels.paused,
    archived: labels.archived,
  };

  return (
    <div className="flex flex-wrap gap-2">
      <SummaryPill
        label={labels.status}
        value={projectStatusLabel[project.status]}
        className={PROJECT_STATUS_STYLES[project.status]}
      />
      <SummaryPill label={labels.pm} value={project.pm_user_id} />
      <SummaryPill label={labels.keeper} value={keeperLabel} helper={keeper?.agent_id} />
      <SummaryPill label={labels.scouts} value={String(project.scouts.length)} />
      <SummaryPill label={labels.recentChanges} value={String(project.recent_changes.length)} />
      <SummaryPill label={labels.projectId} value={project.project_id} mono />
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

function capitalize(value: string, language: "en" | "zh-CN") {
  if (language === "zh-CN") {
    return value === "active" ? "活跃" : value === "paused" ? "暂停" : value === "archived" ? "已归档" : value;
  }

  return value.charAt(0).toUpperCase() + value.slice(1);
}
