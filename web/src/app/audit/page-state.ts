import { isSampleProjectId } from "@/lib/sample-workspace-loader";
import type { ProjectSummary } from "@/types/api";

export type AuditScope = "project" | "platform";

export function normalizeAuditScope(requestedScope: string | null, isAdmin: boolean): AuditScope {
  return requestedScope === "platform" && isAdmin ? "platform" : "project";
}

export function resolveEffectiveAuditProjectId({
  scope,
  explicitProjectId,
  projectIdParam,
  projects,
}: {
  scope: AuditScope;
  explicitProjectId: string;
  projectIdParam: string | null;
  projects: ProjectSummary[] | undefined;
}): string {
  if (scope !== "project") {
    return "";
  }

  const requestedProjectId = explicitProjectId || projectIdParam || "";
  if (!requestedProjectId) {
    return "";
  }
  if (isSampleProjectId(requestedProjectId)) {
    return requestedProjectId;
  }
  if (!projects) {
    return "";
  }
  return projects.some((project) => project.project_id === requestedProjectId) ? requestedProjectId : "";
}
