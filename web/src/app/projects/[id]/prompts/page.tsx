"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { PromptReviewPanel } from "@/components/prompt-review-panel";
import { ProjectReadOnlyBanner } from "@/components/project-read-only-banner";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { Surface } from "@/components/ui/surface";
import { projectsApi } from "@/lib/api";

export default function PromptTestsPage() {
  const params = useParams();
  const projectId = params.id as string;
  const queryClient = useQueryClient();
  const [manualSelectedTestId, setManualSelectedTestId] = useState<string | null>(null);
  const { t } = useDashboardLanguage();

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
  });

  const { data: tests, isPending: testsPending, error: testsError } = useQuery({
    queryKey: ["prompt-tests", projectId],
    queryFn: () => projectsApi.listPromptTests(projectId),
    enabled: !!project && project.status !== "archived",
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

  if (projectPending || (project?.status !== "archived" && testsPending)) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{t("promptReview.page.loading")}</div>
      </div>
    );
  }

  if (projectError || testsError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">{t("promptReview.page.failed")}</div>
      </div>
    );
  }

  if (project.status === "archived") {
    return (
      <ProjectWorkspaceShell
        project={project}
        projectId={projectId}
        title={project.project_name}
        subtitle={t("promptReview.page.subtitle")}
        actions={(
          <>
            <ActionLink href={`/projects/${projectId}/runs`} variant="subtle" className="flex-1 justify-center sm:flex-none">
              {t("promptReview.page.openRuns")}
            </ActionLink>
            <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="flex-1 justify-center sm:flex-none">
              {t("promptReview.page.openConfiguration")}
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
          title={t("promptReview.page.archivedTitle")}
          description={t("promptReview.page.archivedDescription")}
          actions={(
            <>
              <ActionLink href={`/projects/${projectId}/runs`} variant="accent">
                {t("promptReview.page.openRuns")}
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

  const pendingCount = tests?.filter((test) => test.status === "pending").length ?? 0;
  const approvedCount = tests?.filter((test) => test.status === "approved").length ?? 0;
  const rejectedCount = tests?.filter((test) => test.status === "rejected").length ?? 0;

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle={t("promptReview.page.subtitle")}
      actions={(
        <>
          <ActionLink href={`/projects/${projectId}/runs`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("promptReview.page.openRuns")}
          </ActionLink>
          <ActionLink href={`/projects/${projectId}/dev-tasks`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("promptReview.page.openDevTasks")}
          </ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("promptReview.page.openConfiguration")}
          </ActionLink>
        </>
      )}
    >
      <Surface className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("promptReview.page.title")}</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {t("promptReview.page.description")}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Chip tone="warning">{t("promptReview.page.pendingCount", { count: pendingCount })}</Chip>
            <Chip tone="success">{t("promptReview.page.approvedCount", { count: approvedCount })}</Chip>
            <Chip tone="danger">{t("promptReview.page.rejectedCount", { count: rejectedCount })}</Chip>
          </div>
        </div>

        {!tests || tests.length === 0 ? (
          <EmptyState
            title={t("promptReview.page.emptyTitle")}
            description={t("promptReview.page.emptyDescription")}
            actions={(
              <>
                <ActionLink href={`/projects/${projectId}/runs`} variant="accent">
                  {t("promptReview.page.openRuns")}
                </ActionLink>
                <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">
                  {t("promptReview.page.openConfiguration")}
                </ActionLink>
              </>
            )}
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
