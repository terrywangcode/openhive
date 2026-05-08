"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { WorkRunReviewPanel } from "@/components/dev-task-review-panel";
import { ProjectReadOnlyBanner } from "@/components/project-read-only-banner";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { PageLoader } from "@/components/ui/page-loader";
import { Surface } from "@/components/ui/surface";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { projectsApi } from "@/lib/api";
import type {
  JsonMap,
  packages__shared__api_types__DevTaskArtifactContent as DevTaskArtifactContent,
  packages__shared__api_types__DevTaskArtifactInfo as DevTaskArtifactInfo,
  packages__shared__api_types__DevTaskInfo as DevTaskInfo,
  WorkRunArtifactContent,
  WorkRunArtifactInfo,
  WorkRunInfo,
  WorkRunReviewRequest,
} from "@/types/api";
import { formatErrorMessage, isSandboxUnavailableError, shouldRetryDevTasksQuery } from "./dev-task-query-utils";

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
    queryKey: ["project-work-runs", projectId],
    queryFn: () => projectsApi.listWorkRuns(projectId, { limit: 100 }),
    enabled: !!project && project.status !== "archived",
    refetchInterval: (query) => query.state.error ? false : 5_000,
    refetchOnWindowFocus: false,
    retry: shouldRetryDevTasksQuery,
  });

  const preferredTaskId = useMemo(
    () =>
      tasks?.find((task) => task.status === "awaiting_approval")?.work_run_id ??
      tasks?.find((task) => task.status === "running")?.work_run_id ??
      tasks?.[0]?.work_run_id ??
      null,
    [tasks],
  );
  const selectedTaskId = tasks?.some((task) => task.work_run_id === manualSelectedTaskId)
    ? manualSelectedTaskId
    : preferredTaskId;

  const { data: selectedTask } = useQuery({
    queryKey: ["project-work-run", projectId, selectedTaskId],
    queryFn: () => projectsApi.getWorkRun(projectId, selectedTaskId as string),
    enabled: !!selectedTaskId && project?.status !== "archived",
    refetchInterval: (query) => {
      const taskStatus = query.state.data?.status;
      return taskStatus === "queued" || taskStatus === "running" ? 5_000 : false;
    },
  });

  const { data: artifacts } = useQuery({
    queryKey: ["project-work-run-artifacts", projectId, selectedTaskId],
    queryFn: () => projectsApi.listWorkRunArtifacts(projectId, selectedTaskId as string),
    enabled: !!selectedTaskId && project?.status !== "archived",
  });

  const summaryArtifactId = artifacts?.find((artifact) => artifact.artifact_kind === "summary")?.artifact_id ?? null;
  const reviewArtifactId = artifacts?.find((artifact) => artifact.artifact_kind === "patch")?.artifact_id
    ?? artifacts?.find((artifact) => artifact.artifact_kind !== "summary")?.artifact_id
    ?? null;

  const { data: summaryArtifact } = useQuery({
    queryKey: ["project-work-run-artifact-content", projectId, selectedTaskId, summaryArtifactId],
    queryFn: () => projectsApi.getWorkRunArtifactContent(projectId, selectedTaskId as string, summaryArtifactId as string),
    enabled: !!selectedTaskId && !!summaryArtifactId && project?.status !== "archived",
  });

  const { data: reviewArtifact } = useQuery({
    queryKey: ["project-work-run-artifact-content", projectId, selectedTaskId, reviewArtifactId],
    queryFn: () => projectsApi.getWorkRunArtifactContent(projectId, selectedTaskId as string, reviewArtifactId as string),
    enabled: !!selectedTaskId && !!reviewArtifactId && project?.status !== "archived",
  });

  const { data: runtimeEvents } = useQuery({
    queryKey: ["project-work-run-runtime-events", projectId, selectedTaskId],
    queryFn: () => projectsApi.listWorkRunRuntimeEvents(projectId, selectedTaskId as string),
    enabled: !!selectedTaskId && project?.status !== "archived",
    refetchInterval: selectedTask?.status === "queued" || selectedTask?.status === "running" ? 5_000 : false,
  });

  const approvalMutation = useMutation({
    mutationFn: ({ taskId, action }: { taskId: string; action: WorkRunReviewRequest["action"] }) =>
      projectsApi.reviewWorkRun(projectId, taskId, {
        action,
        reviewed_by: "dashboard",
      }),
    onSuccess: (_, variables) => {
      void queryClient.invalidateQueries({ queryKey: ["project-work-runs", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run", projectId, variables.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run-artifacts", projectId, variables.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run-runtime-events", projectId, variables.taskId] });
    },
  });

  const cancelMutation = useMutation({
    mutationFn: ({ taskId }: { taskId: string }) => projectsApi.cancelWorkRun(projectId, taskId),
    onSuccess: (_, variables) => {
      void queryClient.invalidateQueries({ queryKey: ["project-work-runs", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run", projectId, variables.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run-artifacts", projectId, variables.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run-runtime-events", projectId, variables.taskId] });
    },
  });

  const requeueMutation = useMutation({
    mutationFn: ({ taskId }: { taskId: string }) => projectsApi.requeueWorkRun(projectId, taskId),
    onSuccess: (newRun, variables) => {
      setManualSelectedTaskId(newRun.work_run_id);
      void queryClient.invalidateQueries({ queryKey: ["project-work-runs", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run", projectId, variables.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run", projectId, newRun.work_run_id] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run-artifacts", projectId, variables.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run-runtime-events", projectId, variables.taskId] });
    },
  });

  const resumeMutation = useMutation({
    mutationFn: ({ taskId }: { taskId: string }) => projectsApi.resumeWorkRun(projectId, taskId),
    onSuccess: (resumedRun, variables) => {
      setManualSelectedTaskId(resumedRun.work_run_id);
      void queryClient.invalidateQueries({ queryKey: ["project-work-runs", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run", projectId, variables.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run-artifacts", projectId, variables.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["project-work-run-runtime-events", projectId, variables.taskId] });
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
            <ActionLink href={`/projects/${projectId}/skill-evolution`} variant="subtle" className="flex-1 justify-center sm:flex-none">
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
    task.work_run_id === selectedTask?.work_run_id ? selectedTask : task
  )).map(workRunToDevTask);

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle={t("devTasks.page.subtitle")}
      actions={(
        <>
          <ActionLink href={`/projects/${projectId}/skill-evolution`} variant="subtle" className="flex-1 justify-center sm:flex-none">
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
                <ActionLink href={`/projects/${projectId}/skill-evolution`} variant="accent">
                  {t("devTasks.page.openPrompts")}
                </ActionLink>
                <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">
                  {t("devTasks.page.openLocalChat")}
                </ActionLink>
              </>
            )}
          />
        ) : (
          <WorkRunReviewPanel
            tasks={effectiveTasks}
            selectedTaskId={effectiveSelectedTaskId}
            onSelectTask={setManualSelectedTaskId}
            artifacts={(artifacts ?? []).map(workRunArtifactToDevTaskArtifact)}
            summaryArtifact={summaryArtifact ? workRunArtifactContentToDevTaskArtifactContent(summaryArtifact) : null}
            reviewArtifact={reviewArtifact ? workRunArtifactContentToDevTaskArtifactContent(reviewArtifact) : null}
            runtimeEvents={runtimeEvents?.items ?? []}
            busy={approvalMutation.isPending || cancelMutation.isPending || requeueMutation.isPending || resumeMutation.isPending}
            onApprove={async (taskId) => {
              await approvalMutation.mutateAsync({ taskId, action: "accept" });
            }}
            onReject={async (taskId) => {
              await approvalMutation.mutateAsync({ taskId, action: "reject" });
            }}
            onRequestChanges={async (taskId) => {
              await approvalMutation.mutateAsync({ taskId, action: "request_changes" });
            }}
            onCancel={async (taskId) => {
              await cancelMutation.mutateAsync({ taskId });
            }}
            onResume={async (taskId) => {
              await resumeMutation.mutateAsync({ taskId });
            }}
            onRequeue={async (taskId) => {
              await requeueMutation.mutateAsync({ taskId });
            }}
          />
        )}
      </Surface>
    </ProjectWorkspaceShell>
  );
}

function workRunToDevTask(workRun: WorkRunInfo): DevTaskInfo {
  return {
    id: workRun.work_run_id,
    project_id: workRun.project_id,
    requested_by: workRun.requested_by,
    requested_via_agent_id: workRun.requested_via_agent_id,
    backend: workRun.backend,
    task_type: workRun.run_kind,
    status: workRun.status,
    network_mode: workRun.network_mode,
    recipe_id: workRun.recipe_id,
    execution_profile_id: workRun.execution_profile_id,
    workspace_path: workRun.workspace_path,
    target_paths: workRun.target_paths ?? [],
    prompt: workRun.prompt,
    acceptance_criteria: workRun.acceptance_criteria ?? [],
    execution_intent: workRun.execution_intent ?? {},
    result_summary: workRun.result_summary,
    patch_manifest: getJsonMap(workRun.artifact_manifest, "patch"),
    test_summary: getJsonMap(workRun.artifact_manifest, "test_summary"),
    created_at: workRun.created_at,
    started_at: workRun.started_at,
    finished_at: workRun.finished_at,
    latest_event: workRun.latest_event,
    runtime: workRun.runtime,
  };
}

function workRunArtifactToDevTaskArtifact(artifact: WorkRunArtifactInfo): DevTaskArtifactInfo {
  return {
    artifact_id: artifact.artifact_id,
    kind: artifact.artifact_kind,
    path: artifact.path,
    size_bytes: artifact.size_bytes,
    summary: artifact.summary,
    metadata: artifact.metadata,
  };
}

function workRunArtifactContentToDevTaskArtifactContent(content: WorkRunArtifactContent): DevTaskArtifactContent {
  return {
    artifact_id: content.artifact_id,
    kind: content.artifact_kind,
    encoding: content.encoding,
    content: content.content,
    size_bytes: content.size_bytes,
    metadata: content.metadata,
  };
}

function getJsonMap(value: JsonMap | undefined | null, key: string): JsonMap | null {
  if (!value) {
    return null;
  }
  const item = value[key];
  return isJsonMap(item) ? item : null;
}

function isJsonMap(value: unknown): value is JsonMap {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
