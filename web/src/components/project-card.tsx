import Link from "next/link";
import { AgentStatusBadge } from "@/components/agent-status";
import type { ProjectSummary } from "@/types/api";

const PROJECT_STATUS_COLORS: Record<ProjectSummary["status"], string> = {
  active: "bg-green-100 text-green-800",
  paused: "bg-yellow-100 text-yellow-800",
  archived: "bg-gray-100 text-gray-600",
};

interface ProjectCardProps {
  project: ProjectSummary;
}

export function ProjectCard({ project }: ProjectCardProps) {
  const negativeCount = project.today_negative_count ?? 0;
  const pendingFeedbackCount = project.pending_feedback_count ?? 0;

  return (
    <Link href={`/projects/${project.project_id}`}>
      <div className="bg-white border rounded-lg p-6 hover:shadow-md transition-shadow cursor-pointer h-full flex flex-col">
        <div className="flex justify-between items-start mb-3">
          <h2 className="text-lg font-semibold text-gray-900 truncate pr-2">
            {project.project_name}
          </h2>
          <span
            className={`shrink-0 px-2 py-0.5 rounded text-xs font-medium ${PROJECT_STATUS_COLORS[project.status]}`}
          >
            {project.status}
          </span>
        </div>

        <div className="flex items-center gap-2 mb-4">
          <span className="text-xs text-gray-500">Keeper:</span>
          <AgentStatusBadge status={project.keeper_status} />
        </div>

        <div className="grid grid-cols-3 gap-3 mt-auto">
          <StatBox
            label="Scouts"
            value={project.scout_count}
            color="text-blue-700"
          />
          <StatBox
            label="Negative today"
            value={negativeCount}
            color={negativeCount > 0 ? "text-red-600" : "text-gray-700"}
          />
          <StatBox
            label="Pending feedback"
            value={pendingFeedbackCount}
            color={pendingFeedbackCount > 0 ? "text-orange-600" : "text-gray-700"}
          />
        </div>

        <div className="mt-4 text-xs text-gray-400">
          Created {new Date(project.created_at).toLocaleDateString()} · PM: {project.pm_user_id}
        </div>
      </div>
    </Link>
  );
}

function StatBox({
  label,
  value,
  color,
}: {
  label: string;
  value: number;
  color: string;
}) {
  return (
    <div className="text-center">
      <div className={`text-2xl font-bold ${color}`}>{value}</div>
      <div className="text-xs text-gray-500 mt-0.5">{label}</div>
    </div>
  );
}
