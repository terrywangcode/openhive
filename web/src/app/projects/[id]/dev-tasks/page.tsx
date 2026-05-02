"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { DevTaskReviewPanel } from "@/components/dev-task-review-panel";
import { ProjectReadOnlyBanner } from "@/components/project-read-only-banner";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { PageLoader } from "@/components/ui/page-loader";
import { Surface } from "@/components/ui/surface";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { ApiError, projectsApi } from "@/lib/api";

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

  const {
    data: tasks,
    isPending: tasksPending,
    isFetching: tasksFetching,
    error: tasksError,
    refetch: refetchTasks,
  } = useQuery({
    queryKey: ["project-dev-tasks", projectId],
    queryFn: () => projectsApi.listDevTasks(projectId, { limit: 100 }),
    enabled: !!project && project.status !== "archived",
    refetchInterval: (query) => query.state.error ? false : 5_000,
    refetchOnWindowFocus: false,
    retry: shouldRetryDevTasksQuery,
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
    enabled: !!selectedTaskId && project?.status !== "archived",
    refetchInterval: (query) => {
      const taskStatus = query.state.data?.status;
      return taskStatus === "queued" || taskStatus === "running" ? 5_000 : false;
    },
  });

  const { data: artifacts } = useQuery({
    queryKey: ["project-dev-task-artifacts", projectId, selectedTaskId],
    queryFn: () => projectsApi.listDevTaskArtifacts(projectId, selectedTaskId as string),
    enabled: !!selectedTaskId && project?.status !== "archived",
  });

  const summaryArtifactId = artifacts?.find((artifact) => artifact.kind === "summary")?.artifact_id ?? null;
  const patchArtifactId = artifacts?.find((artifact) => artifact.kind === "patch")?.artifact_id ?? null;

  const { data: summaryArtifact } = useQuery({
    queryKey: ["project-dev-task-artifact-content", projectId, selectedTaskId, summaryArtifactId],
    queryFn: () => projectsApi.getDevTaskArtifactContent(projectId, selectedTaskId as string, summaryArtifactId as string),
    enabled: !!selectedTaskId && !!summaryArtifactId && project?.status !== "archived",
  });

  const { data: patchArtifact } = useQuery({
    queryKey: ["project-dev-task-artifact-content", projectId, selectedTaskId, patchArtifactId],
    queryFn: () => projectsApi.getDevTaskArtifactContent(projectId, selectedTaskId as string, patchArtifactId as string),
    enabled: !!selectedTaskId && !!patchArtifactId && project?.status !== "archived",
  });

  const { data: runtimeEvents } = useQuery({
    queryKey: ["project-dev-task-runtime-events", projectId, selectedTaskId],
    queryFn: () => projectsApi.listDevTaskRuntimeEvents(projectId, selectedTaskId as string),
    enabled: !!selectedTaskId && project?.status !== "archived",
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

  if (projectPending || (project?.status !== "archived" && tasksPending)) {
    return (
      <PageLoader
        title={t("devTasks.page.loadingTitle")}
        description={t("devTasks.page.loadingDescription")}
      />
    );
  }

  if (projectError || !project) {
    return (
      <EmptyState
        title={t("devTasks.page.failedTitle")}
        description={t("devTasks.page.failedDescription")}
        tone="danger"
      />
    );
  }

  if (tasksError && project.status !== "archived") {
    const sandboxUnavailable = isSandboxUnavailableError(tasksError);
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
          </>
        )}
      >
        <Surface className="space-y-4">
          <EmptyState
            title={sandboxUnavailable ? t("devTasks.page.sandboxUnavailableTitle") : t("devTasks.page.failedTitle")}
            description={sandboxUnavailable ? t("devTasks.page.sandboxUnavailableDescription") : t("devTasks.page.failedDescription")}
            tone="danger"
            actions={(
              <Button
                type="button"
                variant="secondary"
                disabled={tasksFetching}
                onClick={() => {
                  void refetchTasks();
                }}
              >
                {tasksFetching ? t("devTasks.page.retrying") : t("devTasks.page.retry")}
              </Button>
            )}
          />
          {sandboxUnavailable ? (
            <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-4 text-left">
              <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("devTasks.page.sandboxSetupTitle")}
              </div>
              <div className="mt-3 grid gap-2">
                <div>
                  <p className="mb-1 text-xs font-medium text-[var(--text-tertiary)]">
                    {t("devTasks.page.sandboxSourceLocalLabel")}
                  </p>
                  <code className="block overflow-x-auto rounded-[0.75rem] bg-[var(--surface-panel)] px-3 py-2 font-mono text-xs text-[var(--text-primary)]">
                    {t("devTasks.page.sandboxRunCommand")}
                  </code>
                </div>
                <div>
                  <p className="mb-1 text-xs font-medium text-[var(--text-tertiary)]">
                    {t("devTasks.page.sandboxContainerLabel")}
                  </p>
                  <code className="block overflow-x-auto rounded-[0.75rem] bg-[var(--surface-panel)] px-3 py-2 font-mono text-xs text-[var(--text-primary)]">
                    {t("devTasks.page.sandboxContainerCommand")}
                  </code>
                </div>
                <code className="block overflow-x-auto rounded-[0.75rem] bg-[var(--surface-panel)] px-3 py-2 font-mono text-xs text-[var(--text-primary)]">
                  {t("devTasks.page.sandboxHealthCommand")}
                </code>
              </div>
              <p className="mt-3 text-sm leading-6 text-[var(--text-secondary)]">
                {t("devTasks.page.sandboxConfigHint")}
              </p>
              <p className="mt-3 break-words text-xs text-[var(--danger-primary)]">
                {t("devTasks.page.gatewayErrorLabel")}: {formatErrorMessage(tasksError)}
              </p>
            </div>
          ) : null}
        </Surface>
      </ProjectWorkspaceShell>
    );
  }

  if (project.status === "archived") {
    return (
      <ProjectWorkspaceShell
        project={project}
        projectId={projectId}
        title={project.project_name}
        subtitle={t("devTasks.page.subtitle")}
        actions={(
          <>
            <ActionLink href={`/projects/${projectId}/runs`} variant="subtle" className="flex-1 justify-center sm:flex-none">
              {t("devTasks.page.openRuns")}
            </ActionLink>
            <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="flex-1 justify-center sm:flex-none">
              {t("workspace.tabs.settings")}
            </ActionLink>
          </>
        )}
      >
        <ProjectReadOnlyBanner
          projectId={projectId}
          title={t("projectOverview.archivedBanner.title")}
          description={t("projectOverview.archivedBanner.description")}
        />
        <EmptyState
          title={t("devTasks.page.archivedTitle")}
          description={t("devTasks.page.archivedDescription")}
          actions={(
            <>
              <ActionLink href={`/projects/${projectId}/runs`} variant="accent">
                {t("devTasks.page.openRuns")}
              </ActionLink>
              <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">
                {t("projectOverview.reviewQueue.detail.openAudit")}
              </ActionLink>
            </>
          )}
        />
      </ProjectWorkspaceShell>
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
            onApprove={async (taskId) => {
              await approvalMutation.mutateAsync({ taskId, approved: true });
            }}
            onReject={async (taskId) => {
              await approvalMutation.mutateAsync({ taskId, approved: false });
            }}
          />
        )}
      </Surface>
    </ProjectWorkspaceShell>
  );
}

export function isSandboxUnavailableError(error: unknown): boolean {
  return (
    error instanceof ApiError
    && error.status === 503
    && formatErrorMessage(error).toLowerCase().includes("sandbox unavailable")
  );
}

export function shouldRetryDevTasksQuery(failureCount: number, error: unknown): boolean {
  return !isSandboxUnavailableError(error) && failureCount < 1;
}

function formatErrorMessage(error: unknown): string {
  if (error instanceof Error && error.message.length > 0) {
    return error.message;
  }
  return "Unknown error";
}
