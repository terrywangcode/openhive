import Link from "next/link";
import { AgentStatusBadge } from "@/components/agent-status";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import type { ProjectSummary } from "@/types/api";

const PROJECT_STATUS_TONE: Record<ProjectSummary["status"], "success" | "warning" | "neutral"> = {
  active: "success",
  paused: "warning",
  archived: "neutral",
};

interface ProjectCardProps {
  project: ProjectSummary;
}

export function ProjectCard({ project }: ProjectCardProps) {
  const negativeCount = project.today_negative_count ?? 0;
  const pendingFeedbackCount = project.pending_feedback_count ?? 0;

  return (
    <Link href={`/projects/${project.project_id}`} className="block h-full">
      <Surface as="article" className="flex h-full flex-col hover:border-[var(--border-strong)] hover:shadow-[var(--dashboard-shadow-raised)]">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="truncate pr-2 text-lg font-semibold text-[var(--text-primary)]">
              {project.project_name}
            </h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">PM: {project.pm_user_id}</p>
          </div>
          <StatusBadge label={project.status} tone={PROJECT_STATUS_TONE[project.status]} />
        </div>

        <div className="mt-4 flex items-center gap-2">
          <span className="text-xs font-medium uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Keeper</span>
          <AgentStatusBadge status={project.keeper_status} />
        </div>

        <div className="mt-5 grid grid-cols-3 gap-3">
          <StatBox label="Scouts" value={project.scout_count} tone="text-sky-700" />
          <StatBox
            label="Negative today"
            value={negativeCount}
            tone={negativeCount > 0 ? "text-rose-700" : "text-[var(--text-primary)]"}
          />
          <StatBox
            label="Pending feedback"
            value={pendingFeedbackCount}
            tone={pendingFeedbackCount > 0 ? "text-amber-700" : "text-[var(--text-primary)]"}
          />
        </div>

        <div className="mt-5 border-t border-[var(--border-subtle)] pt-4 text-xs text-[var(--text-tertiary)]">
          Created {new Date(project.created_at).toLocaleDateString()}
        </div>
      </Surface>
    </Link>
  );
}

function StatBox({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: string;
}) {
  return (
    <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3 text-center">
      <div className={`text-2xl font-semibold ${tone}`}>{value}</div>
      <div className="mt-1 text-[11px] font-medium uppercase tracking-[0.14em] text-[var(--text-tertiary)]">{label}</div>
    </div>
  );
}
