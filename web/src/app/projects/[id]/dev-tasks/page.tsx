"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { DevTaskReviewPanel } from "@/components/dev-task-review-panel";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { PageLoader } from "@/components/ui/page-loader";
import { Surface } from "@/components/ui/surface";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { projectsApi } from "@/lib/api";

export default function ProjectDevTasksPage() {
  const params = useParams();
  const projectId = params.id as string;
  const queryClient = useQueryClient();
  const [manualSelectedTaskId, setManualSelectedTaskId] = useState<string | null>(null);
  const { t } = useDashboardLanguage();

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
  });

  const { data: tasks, isPending: tasksPending, error: tasksError } = useQuery({
    queryKey: ["project-dev-tasks", projectId],
    queryFn: () => projectsApi.listDevTasks(projectId, { limit: 100 }),
    refetchInterval: 5_000,
  });

  const preferredTaskId = useMemo(
    () =>
      tasks?.find((task) => task.status === "awaiting_approval")?.id ??
      tasks?.find((task) => task.status === "running")?.id ??
      tasks?.[0]?.id ??
      null,
    [tasks],
  );
  const selectedTaskId = tasks?.some((task) => task.id === manualSelectedTaskId)
    ? manualSelectedTaskId
    : preferredTaskId;

  const { data: selectedTask } = useQuery({
    queryKey: ["project-dev-task", projectId, selectedTaskId],
    queryFn: () => projectsApi.getDevTask(projectId, selectedTaskId as string),
    enabled: !!selectedTaskId,
    refetchInterval: (query) => {
      const taskStatus = query.state.data?.status;
      return taskStatus === "queued" || taskStatus === "running" ? 5_000 : false;
    },
  });

  const { data: artifacts } = useQuery({
    queryKey: ["project-dev-task-artifacts", projectId, selectedTaskId],
    queryFn: () => projectsApi.listDevTaskArtifacts(projectId, selectedTaskId as string),
    enabled: !!selectedTaskId,
  });

  const summaryArtifactId = artifacts?.find((artifact) => artifact.kind === "summary")?.artifact_id ?? null;
  const patchArtifactId = artifacts?.find((artifact) => artifact.kind === "patch")?.artifact_id ?? null;

  const { data: summaryArtifact } = useQuery({
    queryKey: ["project-dev-task-artifact-content", projectId, selectedTaskId, summaryArtifactId],
    queryFn: () => projectsApi.getDevTaskArtifactContent(projectId, selectedTaskId as string, summaryArtifactId as string),
    enabled: !!selectedTaskId && !!summaryArtifactId,
  });

  const { data: patchArtifact } = useQuery({
    queryKey: ["project-dev-task-artifact-content", projectId, selectedTaskId, patchArtifactId],
    queryFn: () => projectsApi.getDevTaskArtifactContent(projectId, selectedTaskId as string, patchArtifactId as string),
    enabled: !!selectedTaskId && !!patchArtifactId,
  });

  const { data: runtimeEvents } = useQuery({
    queryKey: ["project-dev-task-runtime-events", projectId, selectedTaskId],
    queryFn: () => projectsApi.listDevTaskRuntimeEvents(projectId, selectedTaskId as string),
    enabled: !!selectedTaskId,
    refetchInterval: selectedTask?.status === "queued" || selectedTask?.status === "running" ? 5_000 : false,
  });

  const approvalMutation = useMutation({
    mutationFn: ({ taskId, approved }: { taskId: string; approved: boolean }) =>
      projectsApi.approveDevTask(projectId, taskId, {
        approved,
        approved_by: "dashboard",
      }),
    onSuccess: (_, variables) => {
      void queryClient.invalidateQueries({ queryKey: ["project-dev-tasks", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project-dev-task", projectId, variables.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["project-dev-task-artifacts", projectId, variables.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["project-dev-task-runtime-events", projectId, variables.taskId] });
    },
  });

  if (projectPending || tasksPending) {
    return (
      <PageLoader
        title={t("devTasks.page.loadingTitle")}
        description={t("devTasks.page.loadingDescription")}
      />
    );
  }

  if (projectError || tasksError || !project) {
    return (
      <EmptyState
        title={t("devTasks.page.failedTitle")}
        description={t("devTasks.page.failedDescription")}
        tone="danger"
      />
    );
  }

  const visibleTasks = tasks ?? [];
  const queuedCount = visibleTasks.filter((task) => task.status === "queued").length;
  const runningCount = visibleTasks.filter((task) => task.status === "running").length;
  const reviewCount = visibleTasks.filter((task) => task.status === "awaiting_approval").length;
  const effectiveSelectedTaskId = selectedTaskId ?? null;
  const effectiveTasks = visibleTasks.map((task) => (
    task.id === selectedTask?.id ? selectedTask : task
  ));

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle={t("devTasks.page.subtitle")}
      actions={(
        <>
          <ActionLink href={`/projects/${projectId}/prompts`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("devTasks.page.openPrompts")}
          </ActionLink>
          <ActionLink href={`/projects/${projectId}/runs`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("devTasks.page.openRuns")}
          </ActionLink>
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("devTasks.page.openLocalChat")}
          </ActionLink>
        </>
      )}
    >
      <Surface className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("devTasks.page.title")}</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {t("devTasks.page.description")}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Chip tone="neutral">{t("devTasks.page.queuedCount", { count: queuedCount })}</Chip>
            <Chip tone="warning">{t("devTasks.page.runningCount", { count: runningCount })}</Chip>
            <Chip tone="info">{t("devTasks.page.reviewCount", { count: reviewCount })}</Chip>
          </div>
        </div>

        {effectiveTasks.length === 0 ? (
          <EmptyState
            title={t("devTasks.panel.emptyTitle")}
            description={t("devTasks.panel.emptyDescription")}
            actions={(
              <>
                <ActionLink href={`/projects/${projectId}/prompts`} variant="accent">
                  {t("devTasks.page.openPrompts")}
                </ActionLink>
                <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">
                  {t("devTasks.page.openLocalChat")}
                </ActionLink>
              </>
            )}
          />
        ) : (
          <DevTaskReviewPanel
            tasks={effectiveTasks}
            selectedTaskId={effectiveSelectedTaskId}
            onSelectTask={setManualSelectedTaskId}
            artifacts={artifacts ?? []}
            summaryArtifact={summaryArtifact ?? null}
            patchArtifact={patchArtifact ?? null}
            runtimeEvents={runtimeEvents?.items ?? []}
            busy={approvalMutation.isPending}
            onApprove={(taskId) => approvalMutation.mutate({ taskId, approved: true })}
            onReject={(taskId) => approvalMutation.mutate({ taskId, approved: false })}
          />
        )}
      </Surface>
    </ProjectWorkspaceShell>
  );
}
