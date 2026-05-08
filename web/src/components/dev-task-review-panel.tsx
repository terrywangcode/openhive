"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { RiskyActionDialog } from "@/components/ui/risky-action-dialog";
import { Surface } from "@/components/ui/surface";
import { StatusBadge } from "@/components/ui/status-badge";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardDate, formatDashboardDateTime } from "@/lib/dashboard-format";
import { getDevTaskRuntimeEventProgress, summarizeDevTaskRuntimeEvent } from "@/lib/dev-task-runtime-events";
import type {
  DevTaskRuntimeEventInfo,
  JsonMap,
  packages__shared__api_types__DevTaskArtifactContent as DevTaskArtifactContent,
  packages__shared__api_types__DevTaskArtifactInfo as DevTaskArtifactInfo,
  packages__shared__api_types__DevTaskInfo as DevTaskInfo,
} from "@/types/api";

type WorkRunReviewPanelProps = {
  tasks: DevTaskInfo[];
  selectedTaskId: string | null;
  onSelectTask: (taskId: string) => void;
  artifacts: DevTaskArtifactInfo[];
  summaryArtifact: DevTaskArtifactContent | null;
  reviewArtifact: DevTaskArtifactContent | null;
  runtimeEvents: DevTaskRuntimeEventInfo[];
  busy: boolean;
  onApprove: (taskId: string) => Promise<void> | void;
  onReject: (taskId: string) => Promise<void> | void;
  onRequestChanges: (taskId: string) => Promise<void> | void;
  onCancel?: (taskId: string) => Promise<void> | void;
  onResume?: (taskId: string) => Promise<void> | void;
  onRequeue?: (taskId: string) => Promise<void> | void;
};

type PhasePlanItem = {
  phase: string;
  phaseLabel: string;
  progressPercent: number | null;
  summary: string | null;
};

type ResearchPolicyInfo = {
  mode: string;
  allowedDomains: string[];
  sourceMaterialAvailable: boolean;
  citationRequired: boolean;
};

export function WorkRunReviewPanel({
  tasks,
  selectedTaskId,
  onSelectTask,
  artifacts,
  summaryArtifact,
  reviewArtifact,
  runtimeEvents,
  busy,
  onApprove,
  onReject,
  onRequestChanges,
  onCancel,
  onResume,
  onRequeue,
}: WorkRunReviewPanelProps) {
  const [decisionDialog, setDecisionDialog] = useState<WorkRunDecision | null>(null);
  const { language, t } = useDashboardLanguage();
  const selectedTask =
    tasks.find((task) => task.id === selectedTaskId) ??
    selectDefaultTask(tasks) ??
    null;

  if (selectedTask == null) {
    return (
      <EmptyState
        title={t("devTasks.panel.emptyTitle")}
        description={t("devTasks.panel.emptyDescription")}
      />
    );
  }

  const changedFiles = getStringList(selectedTask.patch_manifest, "changed_files");
  const targetPaths = selectedTask.target_paths ?? [];
  const acceptanceCriteria = selectedTask.acceptance_criteria ?? [];
  const queuedCount = tasks.filter((task) => task.status === "queued").length;
  const runningCount = tasks.filter((task) => task.status === "running").length;
  const reviewCount = tasks.filter((task) => task.status === "awaiting_approval").length;
  const artifactCount = artifacts.length > 0 ? artifacts.length : getNumber(selectedTask.patch_manifest, "artifact_count");
  const latestSummary =
    getString(selectedTask.latest_event?.payload, "summary") ??
    getString(selectedTask.latest_event?.payload, "result_summary") ??
    selectedTask.result_summary;
  const preflightReason = getString(selectedTask.latest_event?.payload, "preflight_reason");
  const preflightChoices = getStringList(selectedTask.latest_event?.payload, "required_user_choices");
  const testSummary = getString(selectedTask.test_summary, "summary");
  const runtimeBudgetSeconds = getPositiveNumber(selectedTask.execution_intent, "runtime_budget_seconds");
  const checkpointIntervalSeconds = getPositiveNumber(selectedTask.execution_intent, "checkpoint_interval_seconds");
  const phasePlan = getPhasePlan(selectedTask.execution_intent);
  const researchPolicy = getResearchPolicy(selectedTask.execution_intent);

  return (
    <div className="grid gap-6 xl:grid-cols-[320px_minmax(0,1fr)]">
      <Surface className="overflow-hidden p-0">
        <div className="border-b border-[var(--border-subtle)] px-5 py-5">
          <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
            {t("devTasks.panel.queueEyebrow")}
          </div>
          <h2 className="mt-2 text-xl font-semibold text-[var(--text-primary)]">{t("devTasks.panel.queueTitle")}</h2>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            {t("devTasks.panel.queueDescription")}
          </p>
        </div>

        <div className="grid grid-cols-3 gap-2 border-b border-[var(--border-subtle)] px-5 py-4 text-center">
          <QueueMetric label={t("devTasks.panel.metric.queued")} value={queuedCount} tone="neutral" />
          <QueueMetric label={t("devTasks.panel.metric.running")} value={runningCount} tone="warning" />
          <QueueMetric label={t("devTasks.panel.metric.review")} value={reviewCount} tone="info" />
        </div>

        <div className="max-h-[720px] space-y-2 overflow-y-auto p-3">
          {tasks.map((task) => {
            const active = task.id === selectedTask.id;
            const changedCount = getStringList(task.patch_manifest, "changed_files").length;
            return (
              <button
                key={task.id}
                type="button"
                onClick={() => onSelectTask(task.id)}
                className={[
                  "w-full cursor-pointer rounded-[1.25rem] border px-4 py-4 text-left transition",
                  active
                    ? "border-[var(--border-strong)] bg-[var(--accent-soft)] shadow-[var(--dashboard-shadow-soft)]"
                    : "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel)]",
                ].join(" ")}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-semibold text-[var(--text-primary)]">{task.task_type}</div>
                    <div className="mt-1 font-mono text-[11px] text-[var(--text-tertiary)]">{task.id}</div>
                  </div>
                  <StatusBadge label={formatStatusLabel(task.status, t)} tone={statusTone(task.status)} />
                </div>

                <div className="mt-3 text-sm text-[var(--text-secondary)]">{formatDateTime(language, task.created_at)}</div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Chip tone="neutral">{task.backend}</Chip>
                  <Chip tone={changedCount > 0 ? "warning" : "neutral"}>
                    {t("devTasks.panel.changedFiles", { count: changedCount })}
                  </Chip>
                </div>
              </button>
            );
          })}
        </div>
      </Surface>

      <section className="space-y-6">
        <Surface className="overflow-hidden p-0">
          <div className="border-b border-[var(--border-subtle)] px-6 py-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
                  {t("devTasks.panel.selectedEyebrow")}
                </div>
                <h2 className="mt-2 text-xl font-semibold text-[var(--text-primary)]">{selectedTask.task_type}</h2>
                <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
                  {selectedTask.prompt}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge label={formatStatusLabel(selectedTask.status, t)} tone={statusTone(selectedTask.status)} />
                <Chip tone="neutral">{selectedTask.backend}</Chip>
                <Chip tone="neutral">{selectedTask.network_mode}</Chip>
              </div>
            </div>
          </div>

          <div className="grid gap-4 px-6 py-5 md:grid-cols-4">
            <ReviewMetricCard
              label={t("devTasks.panel.metric.changedFiles")}
              value={String(changedFiles.length)}
              hint={changedFiles.length > 0 ? t("devTasks.panel.metric.patchImpact") : t("devTasks.panel.metric.noPatch")}
              tone={changedFiles.length > 0 ? "warning" : "neutral"}
            />
            <ReviewMetricCard
              label={t("devTasks.panel.metric.artifacts")}
              value={String(artifactCount)}
              hint={t("devTasks.panel.metric.artifactsHint")}
              tone={artifactCount > 0 ? "info" : "neutral"}
            />
            <ReviewMetricCard
              label={t("devTasks.panel.metric.requestedBy")}
              value={selectedTask.requested_by}
              hint={selectedTask.requested_via_agent_id}
              tone="neutral"
            />
            <ReviewMetricCard
              label={t("devTasks.panel.metric.created")}
              value={formatCompactDateTime(language, selectedTask.created_at)}
              hint={selectedTask.runtime?.execution_class ?? t("devTasks.panel.metric.runtimeMissing")}
              tone="neutral"
            />
          </div>

          {runtimeBudgetSeconds > 0 || checkpointIntervalSeconds > 0 || phasePlan.length > 0 || researchPolicy ? (
            <div className="border-t border-[var(--border-subtle)] px-6 py-5">
              <Surface tone="muted" padding="compact" className="space-y-4 shadow-none">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                      {t("devTasks.panel.longRunningPlan")}
                    </div>
                    <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
                      {t("devTasks.panel.longRunningPlanHint")}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {runtimeBudgetSeconds > 0 ? (
                      <Chip tone="warning">
                        {t("devTasks.panel.runtimeBudget", { duration: formatDuration(runtimeBudgetSeconds) })}
                      </Chip>
                    ) : null}
                    {checkpointIntervalSeconds > 0 ? (
                      <Chip tone="info">
                        {t("devTasks.panel.checkpointInterval", { duration: formatDuration(checkpointIntervalSeconds) })}
                      </Chip>
                    ) : null}
                  </div>
                </div>
                {phasePlan.length > 0 ? (
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
                      {t("devTasks.panel.phasePlan")}
                    </div>
                    <div className="mt-3 grid gap-2 md:grid-cols-2">
                      {phasePlan.map((phase) => (
                        <div
                          key={`${phase.phase}-${phase.progressPercent ?? "na"}`}
                          className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="text-sm font-medium text-[var(--text-primary)]">{phase.phaseLabel}</div>
                            {phase.progressPercent !== null ? <Chip tone="neutral">{phase.progressPercent}%</Chip> : null}
                          </div>
                          {phase.summary ? (
                            <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{phase.summary}</p>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  </div>
                  ) : null}
                {researchPolicy ? (
                  <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
                          {t("devTasks.panel.researchPolicy")}
                        </div>
                        <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">
                          {t("devTasks.panel.researchPolicyHint")}
                        </p>
                      </div>
                      <Chip tone={researchPolicy.mode === "governed_web_research" ? "info" : "neutral"}>
                        {formatResearchMode(researchPolicy.mode, t)}
                      </Chip>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {researchPolicy.sourceMaterialAvailable ? (
                        <Chip tone="neutral">{t("devTasks.panel.sourceMaterialAvailable")}</Chip>
                      ) : null}
                      {researchPolicy.citationRequired ? (
                        <Chip tone="warning">{t("devTasks.panel.citationsRequired")}</Chip>
                      ) : null}
                      {researchPolicy.allowedDomains.map((domain) => (
                        <Chip key={domain} tone="info">{domain}</Chip>
                      ))}
                    </div>
                  </div>
                ) : null}
              </Surface>
            </div>
          ) : null}

          {preflightReason ? (
            <div className="border-t border-[var(--border-subtle)] px-6 py-5">
              <Surface tone="muted" padding="compact" className="border border-[var(--warning-border)] bg-[var(--warning-surface)] shadow-none">
                <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--warning-text)]">
                  {t("devTasks.panel.preflightBlocked")}
                </div>
                <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
                  {latestSummary ?? t("devTasks.panel.preflightBlockedFallback")}
                </p>
                {preflightChoices.length > 0 ? (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {preflightChoices.map((choice) => (
                      <Chip key={choice} tone="warning">{formatPreflightChoice(choice, t)}</Chip>
                    ))}
                  </div>
                ) : null}
              </Surface>
            </div>
          ) : null}

          <div className="grid gap-4 px-6 pb-6 xl:grid-cols-2">
            <DetailListCard
              title={t("devTasks.panel.acceptanceCriteria")}
              items={acceptanceCriteria}
              emptyCopy={t("devTasks.panel.noAcceptanceCriteria")}
            />
            <DetailListCard
              title={t("devTasks.panel.targetPaths")}
              items={targetPaths}
              emptyCopy={t("devTasks.panel.noTargetPaths")}
              mono
            />
          </div>

          <div className="grid gap-4 border-t border-[var(--border-subtle)] px-6 py-5 xl:grid-cols-2">
            <DetailListCard
              title={t("devTasks.panel.changedFilesTitle")}
              items={changedFiles}
              emptyCopy={t("devTasks.panel.noChangedFiles")}
              mono
            />
            <Surface tone="muted" padding="compact" className="space-y-3 shadow-none">
              <div>
                <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  {t("devTasks.panel.latestSummary")}
                </div>
                <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
                  {latestSummary ?? t("devTasks.panel.noLatestSummary")}
                </p>
              </div>
              {testSummary ? (
                <div>
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                    {t("devTasks.panel.testSummary")}
                  </div>
                  <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{testSummary}</p>
                </div>
              ) : null}
            </Surface>
          </div>
        </Surface>

        <Surface className="overflow-hidden p-0">
          <div className="border-b border-[var(--border-subtle)] px-6 py-4">
            <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
              {t("devTasks.panel.evidenceEyebrow")}
            </div>
            <h3 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">{t("devTasks.panel.evidenceTitle")}</h3>
            <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
              {t("devTasks.panel.evidenceDescription")}
            </p>
          </div>

          <div className="grid gap-4 p-6 xl:grid-cols-2">
            <ArtifactPreviewCard
              title={t("devTasks.panel.summary")}
              artifact={summaryArtifact}
              emptyCopy={t("devTasks.panel.noSummaryArtifact")}
            />
            <ArtifactPreviewCard
              title={t("devTasks.panel.reviewArtifact")}
              artifact={reviewArtifact}
              emptyCopy={t("devTasks.panel.noReviewArtifact")}
              mono={isMonospaceReviewArtifact(reviewArtifact)}
            />
          </div>

          <div className="border-t border-[var(--border-subtle)] px-6 py-5">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("devTasks.panel.artifactInventory")}
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              {artifacts.length > 0 ? (
                artifacts.map((artifact) => (
                  <Chip key={artifact.artifact_id} tone="neutral">
                    {artifact.kind}
                  </Chip>
                ))
              ) : (
                <p className="text-sm text-[var(--text-secondary)]">{t("devTasks.panel.noArtifacts")}</p>
              )}
            </div>
          </div>
        </Surface>

        <Surface className="overflow-hidden p-0">
          <div className="border-b border-[var(--border-subtle)] px-6 py-4">
            <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
              {t("devTasks.panel.runtimeEyebrow")}
            </div>
            <h3 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">{t("devTasks.panel.runtimeTitle")}</h3>
          </div>

          <div className="space-y-3 p-6">
            {runtimeEvents.length > 0 ? (
              runtimeEvents.slice(-8).map((event) => (
                <RuntimeEventRow
                  key={`${event.event_kind}-${event.sequence_no}`}
                  event={event}
                  timestamp={formatDateTime(language, event.created_at)}
                />
              ))
            ) : (
              <p className="text-sm text-[var(--text-secondary)]">{t("devTasks.panel.noRuntimeEvents")}</p>
            )}
          </div>
        </Surface>

        <Surface tone="tint" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
                {t("devTasks.panel.decisionEyebrow")}
              </div>
              <h3 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">{t("devTasks.panel.decisionTitle")}</h3>
              <p className="mt-2 max-w-2xl text-sm leading-6 text-[var(--text-secondary)]">
                {t("devTasks.panel.decisionDescription")}
              </p>
            </div>

            {selectedTask.status === "awaiting_approval" ? (
              <div className="flex flex-wrap gap-3">
                <Button type="button" variant="secondary" disabled={busy} onClick={() => setDecisionDialog("reject")}>
                  {t("devTasks.panel.reject")}
                </Button>
                <Button type="button" variant="secondary" disabled={busy} onClick={() => setDecisionDialog("request_changes")}>
                  {t("devTasks.panel.requestChanges")}
                </Button>
                <Button type="button" disabled={busy} onClick={() => setDecisionDialog("approve")}>
                  {t("devTasks.panel.approve")}
                </Button>
              </div>
            ) : canResumeWorkRun(selectedTask.status) && onResume ? (
              <div className="flex flex-wrap items-center gap-3">
                <StatusBadge label={formatStatusLabel(selectedTask.status, t)} tone={statusTone(selectedTask.status)} />
                <Button type="button" disabled={busy} onClick={() => onResume(selectedTask.id)}>
                  {t("devTasks.panel.resumeRun")}
                </Button>
                {onRequeue ? (
                  <Button type="button" variant="secondary" disabled={busy} onClick={() => onRequeue(selectedTask.id)}>
                    {t("devTasks.panel.requeueRun")}
                  </Button>
                ) : null}
              </div>
            ) : canRequeueWorkRun(selectedTask.status) && onRequeue ? (
              <div className="flex flex-wrap items-center gap-3">
                <StatusBadge label={formatStatusLabel(selectedTask.status, t)} tone={statusTone(selectedTask.status)} />
                <Button type="button" variant="secondary" disabled={busy} onClick={() => onRequeue(selectedTask.id)}>
                  {t("devTasks.panel.requeueRun")}
                </Button>
              </div>
            ) : (selectedTask.status === "queued" || selectedTask.status === "running" || selectedTask.status === "stale") && onCancel ? (
              <div className="flex flex-wrap items-center gap-3">
                <StatusBadge label={formatStatusLabel(selectedTask.status, t)} tone={statusTone(selectedTask.status)} />
                <Button type="button" variant="secondary" disabled={busy} onClick={() => setDecisionDialog("cancel")}>
                  {t("devTasks.panel.cancelRun")}
                </Button>
              </div>
            ) : (
              <StatusBadge label={formatStatusLabel(selectedTask.status, t)} tone={statusTone(selectedTask.status)} />
            )}
          </div>
        </Surface>
      </section>

      {decisionDialog ? (
        <RiskyActionDialog
          open
          tone={decisionDialog === "approve" ? "approve" : "danger"}
          title={formatDecisionDialogTitle(decisionDialog, t)}
          description={formatDecisionDialogDescription(decisionDialog, t)}
          targetLabel={t("devTasks.panel.dialog.targetLabel")}
          targetValue={`${selectedTask.task_type} - ${selectedTask.id}`}
          consequences={formatDecisionDialogConsequences(decisionDialog, t)}
          confirmLabel={formatDecisionDialogConfirmLabel(decisionDialog, t)}
          pendingLabel={formatDecisionDialogPendingLabel(decisionDialog, t)}
          cancelLabel={t("devTasks.panel.dialog.cancel")}
          onClose={() => setDecisionDialog(null)}
          errorFallbackMessage={t("devTasks.panel.dialog.decisionFailed")}
          onConfirm={async () => {
            if (decisionDialog === "approve") {
              await onApprove(selectedTask.id);
            } else if (decisionDialog === "request_changes") {
              await onRequestChanges(selectedTask.id);
            } else if (decisionDialog === "cancel") {
              await onCancel?.(selectedTask.id);
            } else {
              await onReject(selectedTask.id);
            }
          }}
        />
      ) : null}
    </div>
  );
}

export const DevTaskReviewPanel = WorkRunReviewPanel;

function RuntimeEventRow({
  event,
  timestamp,
}: {
  event: DevTaskRuntimeEventInfo;
  timestamp: string;
}) {
  const progress = getDevTaskRuntimeEventProgress(event);
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm font-medium text-[var(--text-primary)]">
          {summarizeDevTaskRuntimeEvent(event)}
        </div>
        <div className="font-mono text-[11px] text-[var(--text-tertiary)]">
          #{event.sequence_no} · {timestamp}
        </div>
      </div>
      {progress ? (
        <div className="mt-3 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--text-tertiary)]">
            <span>{progress.label}</span>
            {progress.percent !== null ? <span>{progress.percent}%</span> : null}
          </div>
          {progress.percent !== null ? (
            <div className="h-1.5 overflow-hidden rounded-full bg-[var(--surface-panel)]">
              <div
                className="h-full rounded-full bg-[var(--accent)]"
                style={{ width: `${progress.percent}%` }}
              />
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

type WorkRunDecision = "approve" | "reject" | "request_changes" | "cancel";

function formatDecisionDialogTitle(
  decision: WorkRunDecision,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  if (decision === "approve") {
    return t("devTasks.panel.dialog.approveTitle");
  }
  if (decision === "request_changes") {
    return t("devTasks.panel.dialog.requestChangesTitle");
  }
  if (decision === "cancel") {
    return t("devTasks.panel.dialog.cancelRunTitle");
  }
  return t("devTasks.panel.dialog.rejectTitle");
}

function formatDecisionDialogDescription(
  decision: WorkRunDecision,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  if (decision === "approve") {
    return t("devTasks.panel.dialog.approveDescription");
  }
  if (decision === "request_changes") {
    return t("devTasks.panel.dialog.requestChangesDescription");
  }
  if (decision === "cancel") {
    return t("devTasks.panel.dialog.cancelRunDescription");
  }
  return t("devTasks.panel.dialog.rejectDescription");
}

function formatDecisionDialogConsequences(
  decision: WorkRunDecision,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string[] {
  if (decision === "approve") {
    return [
      t("devTasks.panel.dialog.approveImpactApply"),
      t("devTasks.panel.dialog.approveImpactAudit"),
    ];
  }
  if (decision === "request_changes") {
    return [
      t("devTasks.panel.dialog.requestChangesImpactRevise"),
      t("devTasks.panel.dialog.rejectImpactAudit"),
    ];
  }
  if (decision === "cancel") {
    return [
      t("devTasks.panel.dialog.cancelRunImpactStop"),
      t("devTasks.panel.dialog.cancelRunImpactKeepEvidence"),
    ];
  }
  return [
    t("devTasks.panel.dialog.rejectImpactHold"),
    t("devTasks.panel.dialog.rejectImpactAudit"),
  ];
}

function formatDecisionDialogConfirmLabel(
  decision: WorkRunDecision,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  if (decision === "approve") {
    return t("devTasks.panel.approve");
  }
  if (decision === "request_changes") {
    return t("devTasks.panel.requestChanges");
  }
  if (decision === "cancel") {
    return t("devTasks.panel.cancelRun");
  }
  return t("devTasks.panel.reject");
}

function formatDecisionDialogPendingLabel(
  decision: WorkRunDecision,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  if (decision === "approve") {
    return t("devTasks.panel.dialog.approving");
  }
  if (decision === "request_changes") {
    return t("devTasks.panel.dialog.requestingChanges");
  }
  if (decision === "cancel") {
    return t("devTasks.panel.dialog.cancellingRun");
  }
  return t("devTasks.panel.dialog.rejecting");
}

function selectDefaultTask(tasks: DevTaskInfo[]): DevTaskInfo | null {
  return (
    tasks.find((task) => task.status === "awaiting_approval") ??
    tasks.find((task) => task.status === "running") ??
    tasks[0] ??
    null
  );
}

function QueueMetric({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: "neutral" | "warning" | "info";
}) {
  return (
    <div>
      <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">{label}</div>
      <div className="mt-2 flex justify-center">
        <Chip tone={tone}>{value}</Chip>
      </div>
    </div>
  );
}

function ReviewMetricCard({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string;
  hint: string;
  tone: "neutral" | "warning" | "info";
}) {
  return (
    <Surface tone="muted" padding="compact" className="space-y-2 shadow-none">
      <div className="flex items-center justify-between gap-3">
        <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</p>
        <Chip tone={tone}>{value}</Chip>
      </div>
      <p className="text-sm text-[var(--text-secondary)]">{hint}</p>
    </Surface>
  );
}

function DetailListCard({
  title,
  items,
  emptyCopy,
  mono = false,
}: {
  title: string;
  items: string[];
  emptyCopy: string;
  mono?: boolean;
}) {
  return (
    <Surface tone="muted" padding="compact" className="space-y-3 shadow-none">
      <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{title}</div>
      {items.length > 0 ? (
        <ul className="space-y-2">
          {items.map((item) => (
            <li
              key={item}
              className={[
                "rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2 text-sm text-[var(--text-primary)]",
                mono ? "font-mono text-xs" : "",
              ].join(" ")}
            >
              {item}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-[var(--text-secondary)]">{emptyCopy}</p>
      )}
    </Surface>
  );
}

function ArtifactPreviewCard({
  title,
  artifact,
  emptyCopy,
  mono = false,
}: {
  title: string;
  artifact: DevTaskArtifactContent | null;
  emptyCopy: string;
  mono?: boolean;
}) {
  const { t } = useDashboardLanguage();

  return (
    <Surface tone="muted" padding="compact" className="space-y-3 shadow-none">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{title}</div>
        {artifact ? <Chip tone="neutral">{artifact.kind}</Chip> : null}
      </div>
      {artifact ? (
        <pre
          className={[
            "max-h-[22rem] overflow-auto rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3 text-sm whitespace-pre-wrap break-words text-[var(--text-primary)]",
            mono ? "font-mono text-xs" : "",
          ].join(" ")}
        >
          {artifact.encoding === "utf-8" ? artifact.content : t("devTasks.panel.binaryArtifact")}
        </pre>
      ) : (
        <p className="text-sm text-[var(--text-secondary)]">{emptyCopy}</p>
      )}
    </Surface>
  );
}

function statusTone(status: string): "success" | "warning" | "danger" | "neutral" | "info" {
  if (status === "running") {
    return "warning";
  }
  if (status === "awaiting_approval") {
    return "info";
  }
  if (status === "applied" || status === "completed") {
    return "success";
  }
  if (status === "failed" || status === "rejected" || status === "cancelled") {
    return "danger";
  }
  return "neutral";
}

function canRequeueWorkRun(status: string): boolean {
  return status === "stale" || status === "failed" || status === "cancelled";
}

function canResumeWorkRun(status: string): boolean {
  return status === "stale" || status === "failed";
}

function formatStatusLabel(status: string, t: ReturnType<typeof useDashboardLanguage>["t"]): string {
  if (status === "queued") {
    return t("devTasks.status.queued");
  }
  if (status === "running") {
    return t("devTasks.status.running");
  }
  if (status === "awaiting_approval") {
    return t("devTasks.status.awaiting_approval");
  }
  if (status === "applied") {
    return t("devTasks.status.applied");
  }
  if (status === "completed") {
    return t("devTasks.status.completed");
  }
  if (status === "failed") {
    return t("devTasks.status.failed");
  }
  if (status === "rejected") {
    return t("devTasks.status.rejected");
  }
  if (status === "cancelled") {
    return t("devTasks.status.cancelled");
  }
  return status.replaceAll("_", " ");
}

function formatPreflightChoice(choice: string, t: ReturnType<typeof useDashboardLanguage>["t"]): string {
  if (choice === "provide_sources") {
    return t("devTasks.panel.preflightChoice.provideSources");
  }
  if (choice === "enable_governed_research") {
    return t("devTasks.panel.preflightChoice.enableResearch");
  }
  if (choice === "use_model_background_only") {
    return t("devTasks.panel.preflightChoice.modelBackground");
  }
  if (choice === "configure_research_allowlist") {
    return t("devTasks.panel.preflightChoice.configureAllowlist");
  }
  if (choice === "request_allowlist_update") {
    return t("devTasks.panel.preflightChoice.requestAllowlist");
  }
  return choice.replaceAll("_", " ");
}

function formatResearchMode(mode: string, t: ReturnType<typeof useDashboardLanguage>["t"]): string {
  if (mode === "governed_web_research") {
    return t("devTasks.panel.researchMode.governed");
  }
  if (mode === "provided_sources") {
    return t("devTasks.panel.researchMode.sources");
  }
  if (mode === "model_background_only") {
    return t("devTasks.panel.researchMode.modelBackground");
  }
  if (mode === "needs_input") {
    return t("devTasks.panel.researchMode.needsInput");
  }
  return mode.replaceAll("_", " ");
}

function formatDateTime(language: string, value: string): string {
  return formatDashboardDateTime(language === "zh-CN" ? "zh-CN" : "en", value);
}

function formatCompactDateTime(language: string, value: string): string {
  return formatDashboardDate(language === "zh-CN" ? "zh-CN" : "en", value);
}

function getString(value: Record<string, unknown> | JsonMap | undefined | null, key: string): string | null {
  if (!value) {
    return null;
  }
  const item = value[key];
  return typeof item === "string" && item.length > 0 ? item : null;
}

function getNumber(value: Record<string, unknown> | JsonMap | undefined | null, key: string): number {
  if (!value) {
    return 0;
  }
  const item = value[key];
  return typeof item === "number" ? item : 0;
}

function getPositiveNumber(value: Record<string, unknown> | JsonMap | undefined | null, key: string): number {
  const item = getNumber(value, key);
  return item > 0 ? item : 0;
}

function formatDuration(totalSeconds: number): string {
  const seconds = Math.max(1, Math.round(totalSeconds));
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (hours > 0 && minutes > 0) {
    return `${hours}h ${minutes}m`;
  }
  if (hours > 0) {
    return `${hours}h`;
  }
  if (minutes > 0) {
    return `${minutes}m`;
  }
  return `${seconds}s`;
}

function getStringList(value: Record<string, unknown> | JsonMap | undefined | null, key: string): string[] {
  if (!value) {
    return [];
  }
  const item = value[key];
  if (!Array.isArray(item)) {
    return [];
  }
  return item.filter((entry): entry is string => typeof entry === "string");
}

function getPhasePlan(value: Record<string, unknown> | JsonMap | undefined | null): PhasePlanItem[] {
  if (!value || !Array.isArray(value.phase_plan)) {
    return [];
  }
  return value.phase_plan.flatMap((entry): PhasePlanItem[] => {
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) {
      return [];
    }
    const record = entry as Record<string, unknown>;
    const phase = typeof record.phase === "string" ? record.phase : "";
    const phaseLabel = typeof record.phase_label === "string" ? record.phase_label : "";
    if (!phase || !phaseLabel) {
      return [];
    }
    const progressPercent =
      typeof record.progress_percent === "number" && Number.isFinite(record.progress_percent)
        ? Math.max(0, Math.min(100, Math.round(record.progress_percent)))
        : null;
    const summary = typeof record.summary === "string" && record.summary.length > 0 ? record.summary : null;
    return [{ phase, phaseLabel, progressPercent, summary }];
  });
}

function getResearchPolicy(value: Record<string, unknown> | JsonMap | undefined | null): ResearchPolicyInfo | null {
  if (!value || !value.research_policy || typeof value.research_policy !== "object" || Array.isArray(value.research_policy)) {
    return null;
  }
  const policy = value.research_policy as Record<string, unknown>;
  const mode = typeof policy.mode === "string" && policy.mode.length > 0 ? policy.mode : "";
  if (!mode) {
    return null;
  }
  const allowedDomains = Array.isArray(policy.allowed_domains)
    ? policy.allowed_domains.filter((entry): entry is string => typeof entry === "string" && entry.length > 0)
    : [];
  return {
    mode,
    allowedDomains,
    sourceMaterialAvailable: policy.source_material_available === true,
    citationRequired: policy.citation_required === true,
  };
}

function isMonospaceReviewArtifact(artifact: DevTaskArtifactContent | null): boolean {
  return artifact?.kind === "patch" || artifact?.kind === "log" || artifact?.kind === "diagnostic";
}
