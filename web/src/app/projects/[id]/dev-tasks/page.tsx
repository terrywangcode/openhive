"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { DevTaskReviewPanel } from "@/components/dev-task-review-panel";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { EmptyState } from "@/components/ui/empty-state";
import { PageLoader } from "@/components/ui/page-loader";
import { projectsApi } from "@/lib/api";

export default function ProjectDevTasksPage() {
  const params = useParams();
  const projectId = params.id as string;
  const queryClient = useQueryClient();
  const [manualSelectedTaskId, setManualSelectedTaskId] = useState<string | null>(null);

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
        title="Loading dev tasks"
        description="Preparing the sandbox task queue, evidence, and approval state for this project."
      />
    );
  }

  if (projectError || tasksError || !project) {
    return (
      <EmptyState
        title="Failed to load dev tasks"
        description="The project sandbox review surface could not be loaded."
        tone="danger"
      />
    );
  }

  const visibleTasks = tasks ?? [];
  const effectiveSelectedTaskId = selectedTaskId ?? null;
  const effectiveTasks = visibleTasks.map((task) => (
    task.id === selectedTask?.id ? selectedTask : task
  ));

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle="Inspect sandbox-backed coding tasks, review the generated evidence, and approve or reject changes from one project workspace."
    >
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
    </ProjectWorkspaceShell>
  );
}
