"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { PromptReviewPanel } from "@/components/prompt-review-panel";
import { ProjectReadOnlyBanner } from "@/components/project-read-only-banner";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { SelectField } from "@/components/ui/select-field";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { Surface } from "@/components/ui/surface";
import { projectsApi } from "@/lib/api";
import {
  MobileReviewQueueList,
  ReviewQueueDetailPanel,
  partitionReviewCandidates,
} from "../project-detail-client-page";
import type {
  PostRunReviewCandidate,
  PostRunReviewDecisionResult,
  PromptReviewConfig,
  PromptReviewStepCandidate,
} from "@/types/api";

export default function PromptTestsPage() {
  const params = useParams();
  const projectId = params.id as string;
  const queryClient = useQueryClient();
  const [manualSelectedTestId, setManualSelectedTestId] = useState<string | null>(null);
  const [selectedStepId, setSelectedStepId] = useState<string>("");
  const [candidateMessage, setCandidateMessage] = useState<string | null>(null);
  const [candidateError, setCandidateError] = useState<string | null>(null);
  const [selectedReviewCandidateId, setSelectedReviewCandidateId] = useState<string | null>(null);
  const [reviewActionResult, setReviewActionResult] = useState<PostRunReviewDecisionResult | null>(null);
  const [reviewActionError, setReviewActionError] = useState<string | null>(null);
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

  const { data: promptConfig, isPending: configPending, error: configError } = useQuery({
    queryKey: ["prompt-review-config", projectId],
    queryFn: () => projectsApi.getPromptReviewConfig(projectId),
    enabled: !!project && project.status !== "archived",
  });

  const {
    data: postRunReviewCandidates,
    isPending: reviewCandidatesPending,
    error: reviewCandidatesError,
  } = useQuery({
    queryKey: ["skill-evolution", projectId, "post-run-review", "candidates"],
    queryFn: () => projectsApi.listPostRunReviewCandidates(projectId, { limit: 12 }),
    enabled: !!project && project.status !== "archived",
  });

  const approveMutation = useMutation({
    mutationFn: (testId: string) => projectsApi.approvePromptTest(projectId, testId),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["prompt-tests", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["prompt-review-config", projectId] }),
      ]);
    },
  });

  const rejectMutation = useMutation({
    mutationFn: (testId: string) => projectsApi.rejectPromptTest(projectId, testId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["prompt-tests", projectId] }),
  });

  const saveCandidateMutation = useMutation({
    mutationFn: ({ stepId, shadowPrompt }: { stepId: string; shadowPrompt: string }) => (
      projectsApi.updatePromptCandidate(projectId, {
        step_id: stepId,
        shadow_prompt: shadowPrompt,
      })
    ),
    onSuccess: async () => {
      setCandidateError(null);
      setCandidateMessage(t("promptReview.editor.saveSuccess"));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["prompt-review-config", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["prompt-tests", projectId] }),
      ]);
    },
    onError: (error) => {
      setCandidateMessage(null);
      setCandidateError(error instanceof Error ? error.message : t("promptReview.editor.saveFailed"));
    },
  });

  const saveAndRunMutation = useMutation({
    mutationFn: async ({
      stepId,
      shadowPrompt,
      existingPrompt,
    }: {
      stepId: string;
      shadowPrompt: string;
      existingPrompt: string;
    }) => {
      if (shadowPrompt.length === 0) {
        throw new Error(t("promptReview.editor.saveFailed"));
      }

      if (shadowPrompt !== existingPrompt.trim()) {
        await projectsApi.updatePromptCandidate(projectId, {
          step_id: stepId,
          shadow_prompt: shadowPrompt,
        });
      }

      return projectsApi.runPromptShadowTest(projectId);
    },
    onSuccess: (response) => {
      setCandidateError(null);
      setCandidateMessage(t("promptReview.editor.runSuccess", { count: response.prompt_tests_created }));
    },
    onError: (error) => {
      setCandidateMessage(null);
      setCandidateError(error instanceof Error ? error.message : t("promptReview.editor.runFailed"));
    },
    onSettled: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["prompt-tests", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["prompt-review-config", projectId] }),
      ]);
    },
  });

  const reviewCandidateMutation = useMutation({
    mutationFn: ({ candidateId, approved }: { candidateId: string; approved: boolean }) =>
      projectsApi.reviewPostRunReviewCandidate(projectId, candidateId, { approved }),
    onSuccess: async (result) => {
      setReviewActionResult(result);
      setReviewActionError(null);
      setSelectedReviewCandidateId(result.reviewed_candidate.candidate_id);
      await queryClient.invalidateQueries({ queryKey: ["skill-evolution", projectId, "post-run-review"] });
    },
    onError: (error) => {
      setReviewActionResult(null);
      setReviewActionError(error instanceof Error ? error.message : t("projectOverview.reviewQueue.actions.failed"));
    },
  });

  const preferredSelection = useMemo(
    () => tests?.find((test) => test.status === "pending")?.test_id ?? tests?.[0]?.test_id ?? null,
    [tests],
  );
  const selectedTestId = tests?.some((test) => test.test_id === manualSelectedTestId)
    ? manualSelectedTestId
    : preferredSelection;

  const steps = useMemo(() => promptConfig?.steps ?? [], [promptConfig?.steps]);
  const effectiveSelectedStepId = steps.some((step) => step.step_id === selectedStepId)
    ? selectedStepId
    : steps[0]?.step_id ?? "";
  const selectedStep = useMemo(
    () => steps.find((step) => step.step_id === effectiveSelectedStepId) ?? null,
    [effectiveSelectedStepId, steps],
  );

  if (projectPending || (project?.status !== "archived" && (testsPending || configPending || reviewCandidatesPending))) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{t("promptReview.page.loading")}</div>
      </div>
    );
  }

  if (projectError || testsError || configError || reviewCandidatesError || !project) {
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
  const { actionable: actionableReviewCandidates } = partitionReviewCandidates(postRunReviewCandidates ?? []);
  const activeReviewCandidate = actionableReviewCandidates.find((item) => item.candidate_id === selectedReviewCandidateId)
    ?? (reviewActionResult?.reviewed_candidate.candidate_id === selectedReviewCandidateId
      ? reviewActionResult.reviewed_candidate
      : actionableReviewCandidates[0] ?? null);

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
          <ActionLink href={`/projects/${projectId}/work-runs`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("promptReview.page.openDevTasks")}
          </ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("promptReview.page.openConfiguration")}
          </ActionLink>
        </>
      )}
    >
      <SkillEvolutionReviewCandidates
        projectId={projectId}
        items={actionableReviewCandidates}
        activeCandidate={activeReviewCandidate}
        selectedCandidateId={selectedReviewCandidateId}
        actionResult={activeReviewCandidate?.candidate_id === reviewActionResult?.reviewed_candidate.candidate_id
          ? reviewActionResult
          : null}
        actionError={reviewActionError}
        acting={reviewCandidateMutation.isPending}
        onSelectCandidate={(item) => {
          setSelectedReviewCandidateId(item.candidate_id);
          setReviewActionResult(null);
          setReviewActionError(null);
        }}
        onApprove={(candidateId) => {
          reviewCandidateMutation.mutate({ candidateId, approved: true });
        }}
        onReject={(candidateId) => {
          reviewCandidateMutation.mutate({ candidateId, approved: false });
        }}
      />

      <PromptCandidateEditor
        key={`${selectedStep?.step_id ?? "none"}:${selectedStep?.shadow_prompt ?? ""}`}
        config={promptConfig}
        selectedStep={selectedStep}
        selectedStepId={selectedStep?.step_id ?? effectiveSelectedStepId}
        message={candidateMessage}
        error={candidateError}
        saveBusy={saveCandidateMutation.isPending}
        runBusy={saveAndRunMutation.isPending}
        onSelectStep={(stepId) => {
          setSelectedStepId(stepId);
          setCandidateMessage(null);
          setCandidateError(null);
        }}
        onEdit={() => {
          setCandidateMessage(null);
          setCandidateError(null);
        }}
        onSave={(shadowPrompt) => {
          if (!selectedStep) {
            return;
          }
          saveCandidateMutation.mutate({
            stepId: selectedStep.step_id,
            shadowPrompt: shadowPrompt.trim(),
          });
        }}
        onRun={(shadowPrompt) => {
          if (!selectedStep) {
            return;
          }
          setCandidateMessage(null);
          setCandidateError(null);
          saveAndRunMutation.mutate({
            stepId: selectedStep.step_id,
            shadowPrompt: shadowPrompt.trim(),
            existingPrompt: selectedStep.shadow_prompt ?? "",
          });
        }}
      />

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
            onApprove={(testId) => approveMutation.mutateAsync(testId)}
            onReject={(testId) => rejectMutation.mutateAsync(testId)}
            busy={approveMutation.isPending || rejectMutation.isPending}
          />
        )}
      </Surface>
    </ProjectWorkspaceShell>
  );
}

function SkillEvolutionReviewCandidates({
  projectId,
  items,
  activeCandidate,
  selectedCandidateId,
  actionResult,
  actionError,
  acting,
  onSelectCandidate,
  onApprove,
  onReject,
}: {
  projectId: string;
  items: PostRunReviewCandidate[];
  activeCandidate: PostRunReviewCandidate | null;
  selectedCandidateId: string | null;
  actionResult: PostRunReviewDecisionResult | null;
  actionError: string | null;
  acting: boolean;
  onSelectCandidate: (item: PostRunReviewCandidate) => void;
  onApprove: (candidateId: string) => void;
  onReject: (candidateId: string) => void;
}) {
  const { t } = useDashboardLanguage();
  const pendingCount = items.filter((item) => item.status === "pending").length;

  return (
    <Surface className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-3xl">
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">
            {t("projectOverview.reviewQueue.title")}
          </h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t("projectOverview.reviewQueue.description")}
          </p>
        </div>
        <Chip tone={pendingCount > 0 ? "warning" : "neutral"}>
          {t("projectOverview.reviewQueue.count", { count: pendingCount })}
        </Chip>
      </div>

      {items.length === 0 || !activeCandidate ? (
        <EmptyState
          title={t("projectOverview.reviewQueue.emptyTitle")}
          description={t("projectOverview.reviewQueue.emptyDescription")}
        />
      ) : (
        <div className="grid gap-5 xl:grid-cols-[minmax(260px,0.42fr)_minmax(0,1fr)]">
          <MobileReviewQueueList
            items={items}
            activeCandidateId={selectedCandidateId ?? activeCandidate.candidate_id}
            onReview={onSelectCandidate}
          />
          <ReviewQueueDetailPanel
            item={activeCandidate}
            projectId={projectId}
            actionResult={actionResult}
            actionError={actionError}
            acting={acting}
            onApprove={() => onApprove(activeCandidate.candidate_id)}
            onReject={() => onReject(activeCandidate.candidate_id)}
          />
        </div>
      )}
    </Surface>
  );
}

function PromptCandidateEditor({
  config,
  selectedStep,
  selectedStepId,
  message,
  error,
  saveBusy,
  runBusy,
  onSelectStep,
  onEdit,
  onSave,
  onRun,
}: {
  config: PromptReviewConfig | undefined;
  selectedStep: PromptReviewStepCandidate | null;
  selectedStepId: string;
  message: string | null;
  error: string | null;
  saveBusy: boolean;
  runBusy: boolean;
  onSelectStep: (stepId: string) => void;
  onEdit: () => void;
  onSave: (shadowPrompt: string) => void;
  onRun: (shadowPrompt: string) => void;
}) {
  const { t } = useDashboardLanguage();
  const [draftPrompt, setDraftPrompt] = useState(selectedStep?.shadow_prompt ?? "");
  const steps = config?.steps ?? [];
  const activePrompt = selectedStep?.production_prompt ?? selectedStep?.prompt ?? "";
  const existingCandidate = selectedStep?.shadow_prompt ?? "";
  const trimmedDraftPrompt = draftPrompt.trim();
  const isDirtyCandidate = trimmedDraftPrompt !== existingCandidate.trim();
  const hasCandidate = trimmedDraftPrompt.length > 0 || existingCandidate.trim().length > 0;
  const saveDisabled = !selectedStep || trimmedDraftPrompt.length === 0 || !isDirtyCandidate || saveBusy || runBusy;
  const runDisabled = !selectedStep || trimmedDraftPrompt.length === 0 || saveBusy || runBusy;

  return (
    <Surface className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-3xl">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("promptReview.editor.eyebrow")}
          </p>
          <h2 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">
            {t("promptReview.editor.title")}
          </h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t("promptReview.editor.description")}
          </p>
        </div>
        <Chip tone={hasCandidate ? "warning" : "neutral"}>
          {hasCandidate ? t("promptReview.editor.candidateReady") : t("promptReview.editor.noCandidate")}
        </Chip>
      </div>

      {steps.length === 0 ? (
        <EmptyState
          title={t("promptReview.editor.noStepsTitle")}
          description={t("promptReview.editor.noStepsDescription")}
        />
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-[minmax(220px,0.35fr)_minmax(0,1fr)]">
            <SelectField
              label={t("promptReview.editor.stepLabel")}
              value={selectedStepId}
              onChange={(event) => onSelectStep(event.target.value)}
              options={steps.map((step) => ({
                value: step.step_id,
                label: step.step_id,
              }))}
              helperText={t("promptReview.editor.pipelineLabel", { name: config?.pipeline_name ?? "pipeline" })}
            />
            <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
                {t("promptReview.editor.loopTitle")}
              </p>
              <p className="mt-2 text-sm text-[var(--text-secondary)]">
                {t("promptReview.editor.loopDescription")}
              </p>
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <label className="block">
              <span className="text-xs font-semibold uppercase tracking-[0.14em] text-[var(--text-tertiary)]">
                {t("promptReview.editor.productionPrompt")}
              </span>
              <textarea
                className="mt-2 min-h-44 w-full resize-y rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-3 font-mono text-xs text-[var(--text-secondary)]"
                readOnly
                value={activePrompt}
              />
            </label>
            <label className="block">
              <span className="text-xs font-semibold uppercase tracking-[0.14em] text-[var(--text-tertiary)]">
                {t("promptReview.editor.candidatePrompt")}
              </span>
              <textarea
                className="mt-2 min-h-44 w-full resize-y rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-3 font-mono text-xs text-[var(--text-primary)] outline-none transition focus:border-[var(--border-strong)]"
                value={draftPrompt}
                onChange={(event) => {
                  setDraftPrompt(event.target.value);
                  onEdit();
                }}
                placeholder={t("promptReview.editor.candidatePlaceholder")}
              />
            </label>
          </div>

          {message ? (
            <p role="status" className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
              {message}
            </p>
          ) : null}
          {error ? (
            <p role="alert" className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
              {error}
            </p>
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-[var(--text-secondary)]">
              {t("promptReview.editor.actionHint")}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                onClick={() => onSave(draftPrompt)}
                disabled={saveDisabled}
              >
                {saveBusy ? t("promptReview.editor.saving") : t("promptReview.editor.save")}
              </Button>
              <Button
                variant="primary"
                onClick={() => onRun(draftPrompt)}
                disabled={runDisabled}
              >
                {runBusy
                  ? t("promptReview.editor.running")
                  : isDirtyCandidate
                    ? t("promptReview.editor.saveAndRun")
                    : t("promptReview.editor.run")}
              </Button>
            </div>
          </div>
        </>
      )}
    </Surface>
  );
}
