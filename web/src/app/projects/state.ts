import type { ProjectSummary } from "@/types/api";

export type ProjectStatusFilter = "all" | ProjectSummary["status"];

export function resolveProjectStatusScope(
  statusFilter: ProjectStatusFilter,
): ProjectSummary["status"][] {
  if (statusFilter === "all") {
    return ["active", "paused", "archived"];
  }

  return [statusFilter];
}

export function hasActiveProjectFilters({
  query,
  statusFilter,
  keeperFilter,
}: {
  query: string;
  statusFilter: ProjectStatusFilter;
  keeperFilter: string;
}) {
  return query.trim().length > 0 || statusFilter !== "active" || keeperFilter !== "all";
}
