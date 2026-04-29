"use client";

import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { RunDetailPanel } from "@/components/run-detail";
import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { Surface } from "@/components/ui/surface";
import { projectsApi } from "@/lib/api";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { getSampleRunDetailById } from "@/lib/sample-workspace";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";
import type { RuntimeApprovalResumeRequest } from "@/types/api";

export default function ProjectRunDetailPage() {
  const params = useParams();
  const projectId = params.id as string;
  const runId = params.runId as string;
  const { language, t } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);
  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: !sampleWorkspace,
  });

  const { data: run, isPending, error } = useQuery({
    queryKey: ["project-run", projectId, runId],
    queryFn: () => projectsApi.getRun(projectId, runId),
    enabled: !sampleWorkspace,
  });

  const effectiveProject = sampleWorkspace?.project ?? project;
  const effectiveRun = sampleWorkspace ? getSampleRunDetailById(runId, sampleWorkspace) : run;
  const approvalMutation = useMutation({
    mutationFn: (data: RuntimeApprovalResumeRequest) => projectsApi.resumeRunApproval(projectId, runId, data),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["project-run", projectId, runId] }),
  });

  if (!sampleWorkspace && (isPending || projectPending)) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{t("projectRuns.detail.loading")}</div>
      </div>
    );
  }

  if (error || projectError || !effectiveRun || !effectiveProject) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">{t("projectRuns.detail.loadFailed")}</div>
      </div>
    );
  }

  return (
    <ProjectWorkspaceShell
      project={effectiveProject}
      projectId={projectId}
      title={effectiveProject.project_name}
      subtitle={t("projectRuns.detail.consoleSubtitle")}
      actions={(
        <>
          <ActionLink href={`/projects/${projectId}/runs`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("projectRuns.detail.backToRuns")}
          </ActionLink>
          <ActionLink href={`/projects/${projectId}/usage`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("workspace.tabs.monitoring")}
          </ActionLink>
          <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("route.audit")}
          </ActionLink>
        </>
      )}
    >
      <Surface tone="tint" className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("projectRuns.detail.pageKicker")}
            </p>
            <h2 className="mt-1 break-all font-mono text-base font-semibold text-[var(--text-primary)]">{effectiveRun.run_id}</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {sampleWorkspace
                ? t("projectRuns.detail.sampleDescription")
                : t("projectRuns.detail.standardDescription")}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Chip tone="neutral">{effectiveRun.agent_id}</Chip>
            <Chip tone="neutral">{effectiveRun.trace_id ?? t("runDetail.none")}</Chip>
            <Chip tone={effectiveRun.status === "completed" ? "success" : effectiveRun.status === "failed" ? "danger" : "warning"}>
              {formatRunStatus(effectiveRun.status, t)}
            </Chip>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Chip tone="neutral">
            {effectiveRun.started_at
              ? formatDashboardDateTime(language, effectiveRun.started_at)
              : t("runDetail.none")}
          </Chip>
          <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle">{t("workspace.tabs.sessions")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">{t("workspace.tabs.localChat")}</ActionLink>
        </div>
      </Surface>

      <RunDetailPanel
        run={effectiveRun}
        selectedRunId={effectiveRun.run_id}
        onSelectRun={() => {}}
        runIds={[effectiveRun.run_id]}
        context="project"
        onResumeApproval={sampleWorkspace ? undefined : (request) => approvalMutation.mutate(request)}
        approvalBusy={approvalMutation.isPending}
        approvalError={approvalMutation.error instanceof Error ? approvalMutation.error.message : null}
      />
    </ProjectWorkspaceShell>
  );
}

function formatRunStatus(status: string, t: ReturnType<typeof useDashboardLanguage>["t"]) {
  const statusKeyMap: Record<string, "runDetail.status.completed" | "runDetail.status.failed" | "runDetail.status.running" | "runDetail.status.awaitingApproval"> = {
    completed: "runDetail.status.completed",
    failed: "runDetail.status.failed",
    running: "runDetail.status.running",
    awaiting_approval: "runDetail.status.awaitingApproval",
  };

  return statusKeyMap[status] ? t(statusKeyMap[status]) : status;
}
