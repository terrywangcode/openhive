"use client";

import Link from "next/link";
import { formatDashboardDate, formatDashboardRelativeTime } from "@/lib/dashboard-format";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { StatusBadge } from "@/components/ui/status-badge";
import { cx } from "@/components/ui/cx";
import type { ProjectSummary } from "@/types/api";

const PROJECT_STATUS_TONE: Record<ProjectSummary["status"], "success" | "warning" | "neutral"> = {
  active: "success",
  paused: "warning",
  archived: "neutral",
};

export function ProjectOperationsTable({
  projects,
  currentProjectId,
}: {
  projects: ProjectSummary[];
  currentProjectId?: string | null;
}) {
  const { language, t } = useDashboardLanguage();

  return (
    <div className="overflow-hidden rounded-[1.25rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)]">
      <div className="hidden grid-cols-[minmax(0,2.2fr)_minmax(8rem,0.9fr)_minmax(8rem,0.9fr)_minmax(8rem,0.9fr)_auto] gap-4 border-b border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-5 py-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)] lg:grid">
        <div>{t("projectsTable.columns.project")}</div>
        <div>{t("projectsTable.columns.signals")}</div>
        <div>{t("projectsTable.columns.setup")}</div>
        <div>{t("projectsTable.columns.activity")}</div>
        <div>{t("projectsTable.columns.actions")}</div>
      </div>

      <div className="space-y-3 bg-[var(--surface-panel-muted)] p-3">
        {projects.map((project) => {
          const isCurrent = currentProjectId === project.project_id;
          const activeAgentCount = countEstimatedActiveAgents(project);

          return (
            <article
              key={project.project_id}
              className={cx(
                "grid min-h-[72px] gap-4 rounded-[14px] border border-[var(--border-subtle)] bg-[#fcfcfb] px-4 py-[15px] transition lg:grid-cols-[minmax(0,2.2fr)_minmax(8rem,0.9fr)_minmax(8rem,0.9fr)_minmax(8rem,0.9fr)_auto]",
                isCurrent
                  ? "border-[#cfded5] bg-[linear-gradient(180deg,#fcfdfb_0%,#f3f8f5_100%)] shadow-[inset_3px_0_0_#1a7f5a]"
                  : "hover:-translate-y-px hover:border-[#d4dad1] hover:bg-[#f8faf7] hover:shadow-[0_14px_30px_rgba(19,27,21,0.06)]",
                isCurrent
                  ? "hover:border-[#c4d7cd] hover:bg-[linear-gradient(180deg,#fbfdfa_0%,#eef6f1_100%)] hover:shadow-[inset_3px_0_0_#1a7f5a,0_14px_30px_rgba(19,27,21,0.06)]"
                  : "",
              )}
            >
              <div className="min-w-0 space-y-2">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <Link
                    href={`/projects/${project.project_id}`}
                    className="inline-flex min-h-11 max-w-full items-center rounded-[0.65rem] text-[0.98rem] font-semibold text-[var(--text-primary)] transition hover:text-[#0f5a43] md:min-h-0"
                  >
                    {project.project_name}
                  </Link>
                <div className="flex flex-wrap items-start justify-end gap-1.5">
                    {isCurrent ? <CurrentProjectChip /> : null}
                    <StatusBadge label={formatProjectStatusLabel(project.status, t)} tone={PROJECT_STATUS_TONE[project.status]} />
                  </div>
                </div>

                <p className="max-w-3xl text-[0.82rem] leading-6 text-[var(--text-secondary)]">
                  {buildProjectSummary(project, t)}
                </p>

                <div className="flex flex-wrap items-center gap-1.5">
                  <ProjectMetaChip label={t("projectsTable.meta.projectId")} value={project.project_id} mono />
                  <ProjectMetaChip label={t("projectsTable.meta.pm")} value={project.pm_user_id} />
                  <ProjectMetaChip label={t("projectsTable.meta.created")} value={formatDashboardDate(language, project.created_at)} />
                </div>
              </div>

              <ProjectStatCell
                label={t("projectsTable.columns.signals")}
                primary={t("projectsTable.signals.flagged", { count: project.today_signal_count ?? 0 })}
                secondary={t("projectsTable.signals.pendingReview", { count: project.pending_signal_count ?? 0 })}
              />

              <ProjectStatCell
                label={t("projectsTable.columns.setup")}
                primary={project.keeper_status === "active" ? t("projectsTable.setup.keeperPairing") : t("projectsTable.setup.keeperNeedsSetup")}
                secondary={t("projectsTable.setup.scouts", { count: project.scout_count })}
              />

              <ProjectStatCell
                label={t("projectsTable.columns.activity")}
                primary={formatDashboardRelativeTime(language, project.created_at)}
                secondary={t("projectsTable.activity.activeAgents", { count: activeAgentCount })}
              />

              <div className="flex flex-wrap items-center gap-[7px] lg:flex-col lg:items-end lg:justify-center">
                <ProjectActionLink href={`/projects/${project.project_id}`} icon="open" primary>
                  {t("projectsTable.actions.open")}
                </ProjectActionLink>
                <ProjectActionLink href={`/audit?projectId=${encodeURIComponent(project.project_id)}`} icon="audit">
                  {t("projectsTable.actions.audit")}
                </ProjectActionLink>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}

function ProjectStatCell({
  label,
  primary,
  secondary,
}: {
  label: string;
  primary: string;
  secondary: string;
}) {
  return (
    <div className="space-y-1 lg:space-y-[4px] lg:pt-[3px]">
      <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)] lg:hidden">
        {label}
      </div>
      <div className="text-[0.87rem] font-semibold leading-[1.35] text-[var(--text-primary)]">{primary}</div>
      <div className="text-[0.76rem] text-[var(--text-secondary)]">{secondary}</div>
    </div>
  );
}

function CurrentProjectChip() {
  const { t } = useDashboardLanguage();

  return (
    <span className="inline-flex items-center whitespace-nowrap rounded-full bg-[#e8f4ee] px-2 py-[3px] text-[0.72rem] font-semibold tracking-[0.02em] text-[#13533f]">
      {t("projectsTable.currentProject")}
    </span>
  );
}

function ProjectActionLink({
  href,
  icon,
  primary = false,
  children,
}: {
  href: string;
  icon: "open" | "audit";
  primary?: boolean;
  children: string;
}) {
  return (
    <Link
      href={href}
      className={cx(
        "inline-flex min-h-11 min-w-[78px] cursor-pointer items-center justify-start gap-[7px] rounded-[10px] border px-[10px] py-[6px] text-[0.79rem] font-semibold leading-none tracking-[-0.02em] no-underline transition md:min-h-7",
        primary
          ? "border-[#dbe9e2] bg-[#edf5f1] text-[#114f3d] hover:![transform:translateY(-1px)] hover:border-[#cfe0d8] hover:bg-[#e5f1eb]"
          : "border-transparent bg-transparent text-[var(--text-secondary)] hover:![transform:translateY(-1px)] hover:border-[#dde2db] hover:bg-[#f1f4ef] hover:text-[var(--text-primary)]",
      )}
    >
      <span
        aria-hidden="true"
        className={cx(
          "relative h-[14px] w-[14px] shrink-0 rounded-[4px] border border-current opacity-80",
          icon === "open" ? "after:absolute after:right-[2px] after:top-[2px] after:h-[4px] after:w-[4px] after:border-r after:border-t after:border-current after:content-['']" : "",
          icon === "audit"
            ? "before:absolute before:left-[3px] before:right-[3px] before:top-[4px] before:border-t before:border-current before:content-[''] after:absolute after:left-[3px] after:right-[3px] after:top-[8px] after:border-t after:border-current after:content-['']"
            : "",
        )}
      />
      <span>{children}</span>
    </Link>
  );
}

function ProjectMetaChip({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-2 py-[5px] text-[11px] text-[var(--text-secondary)]">
      <span className="font-medium uppercase tracking-[0.08em] text-[var(--text-tertiary)]">{label}</span>
      <span className={mono ? "font-mono text-[10px] text-[var(--text-primary)]" : "text-[var(--text-primary)]"}>
        {value}
      </span>
    </span>
  );
}

function countEstimatedActiveAgents(project: ProjectSummary) {
  let count = 0;

  if (project.keeper_status === "active") {
    count += 1;
  }

  count += project.scout_count;

  if (project.pipeline_status === "running") {
    count += 1;
  }

  return count;
}

function buildProjectSummary(project: ProjectSummary, t: ReturnType<typeof useDashboardLanguage>["t"]) {
  const keeperSummary = project.keeper_status === "active"
    ? t("projectsTable.summary.keeperOnline")
    : t("projectsTable.summary.keeperNeedsSetup");
  const pipelineSummary = project.pipeline_status === "running"
    ? t("projectsTable.summary.pipelineMonitoring")
    : t("projectsTable.summary.pipelineNotConfigured");

  return t("projectsTable.summary.full", {
    keeper: keeperSummary,
    pipeline: pipelineSummary,
    owner: project.pm_user_id,
  });
}

function formatProjectStatusLabel(
  status: ProjectSummary["status"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<ProjectSummary["status"], string> = {
    active: t("projectsTable.status.active"),
    paused: t("projectsTable.status.paused"),
    archived: t("projectsTable.status.archived"),
  };
  return labels[status];
}
