"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { PromptReviewPanel } from "@/components/prompt-review-panel";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { Surface } from "@/components/ui/surface";
import { projectsApi } from "@/lib/api";

export default function PromptTestsPage() {
  const params = useParams();
  const projectId = params.id as string;
  const queryClient = useQueryClient();
  const [manualSelectedTestId, setManualSelectedTestId] = useState<string | null>(null);

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
  });

  const { data: tests, isPending: testsPending, error: testsError } = useQuery({
    queryKey: ["prompt-tests", projectId],
    queryFn: () => projectsApi.listPromptTests(projectId),
  });

  const approveMutation = useMutation({
    mutationFn: (testId: string) => projectsApi.approvePromptTest(projectId, testId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["prompt-tests", projectId] }),
  });

  const rejectMutation = useMutation({
    mutationFn: (testId: string) => projectsApi.rejectPromptTest(projectId, testId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["prompt-tests", projectId] }),
  });

  const preferredSelection = useMemo(
    () => tests?.find((test) => test.status === "pending")?.test_id ?? tests?.[0]?.test_id ?? null,
    [tests],
  );
  const selectedTestId = tests?.some((test) => test.test_id === manualSelectedTestId)
    ? manualSelectedTestId
    : preferredSelection;

  if (projectPending || testsPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">Loading prompt review...</div>
      </div>
    );
  }

  if (projectError || testsError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">Failed to load prompt tests.</div>
      </div>
    );
  }

  const pendingCount = tests?.filter((test) => test.status === "pending").length ?? 0;
  const approvedCount = tests?.filter((test) => test.status === "approved").length ?? 0;
  const rejectedCount = tests?.filter((test) => test.status === "rejected").length ?? 0;

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle="Review prompt variants, output deltas, and publish decisions from one project view."
    >
      <Surface className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">Prompt review</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Compare current and proposed prompts, inspect output deltas, and record a clear publish decision without leaving the project.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Chip tone="warning">{pendingCount} pending</Chip>
            <Chip tone="success">{approvedCount} approved</Chip>
            <Chip tone="danger">{rejectedCount} rejected</Chip>
          </div>
        </div>

        {!tests || tests.length === 0 ? (
          <EmptyState
            title="No prompt review items"
            description="Add a prompt variant to a step. The next run will create a side-by-side review item here."
          />
        ) : (
          <PromptReviewPanel
            tests={tests}
            selectedTestId={selectedTestId}
            onSelectTest={setManualSelectedTestId}
            onApprove={(testId) => approveMutation.mutate(testId)}
            onReject={(testId) => rejectMutation.mutate(testId)}
            busy={approveMutation.isPending || rejectMutation.isPending}
          />
        )}
      </Surface>
    </ProjectWorkspaceShell>
  );
}
