"use client";

import { useState } from "react";
import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { cx } from "@/components/ui/cx";
import { GovernedChangeReviewPanel } from "@/components/governed-change-review-panel";
import { OperationalActionCard } from "@/components/operational-action-card";
import { SkillAssignmentAuditSummary, parseSkillAssignmentAuditPayload } from "@/components/skill-assignment-audit-summary";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ChangeDecisionResult, ChangeRecord } from "@/types/api";

const CHANGE_TYPE_TONES: Record<ChangeRecord["change_type"], "info" | "accent" | "warning" | "neutral"> = {
  config_update: "info",
  prompt_update: "accent",
  prompt_test_review: "accent",
  memory_promotion: "accent",
  skill_update: "info",
  skill_install: "accent",
  pipeline_deploy: "warning",
  manual: "neutral",
  capability_usage: "info",
  business_action: "warning",
};

const STATUS_COLORS: Record<ChangeRecord["status"], string> = {
  pending: "text-[var(--warning-primary)]",
  approved: "text-emerald-700",
  rejected: "text-[var(--danger-primary)]",
  applied: "text-[var(--text-secondary)]",
  failed: "text-[var(--danger-primary)]",
  suppressed: "text-amber-700",
};

interface ChangeDiffProps {
  change: ChangeRecord;
  projectId?: string;
  reviewActionResult?: ChangeDecisionResult | null;
  reviewActionError?: string | null;
  reviewActing?: boolean;
  onApproveChange?: () => void;
  onRejectChange?: () => void;
}

export function ChangeDiff({
  change,
  projectId,
  reviewActionResult = null,
  reviewActionError = null,
  reviewActing = false,
  onApproveChange,
  onRejectChange,
}: ChangeDiffProps) {
  const [expanded, setExpanded] = useState(false);
  const { language, t } = useDashboardLanguage();
  const hasDiff = !!change.diff_content;
  const hasSkillAssignmentSummary = parseSkillAssignmentAuditPayload(change) !== null;
  const triggeredByLabel = (
    change.agent_id === "queen:__platform__"
      ? t("projectCommon.change.triggeredBy.queen")
      : formatChangeTriggeredByLabel(change.triggered_by, t)
  );
  const queenRunHref = (
    change.agent_id === "queen:__platform__" && change.related_run_id
      ? `/admin?queenRun=${encodeURIComponent(change.related_run_id)}`
      : null
  );

  return (
    <div className="overflow-hidden rounded-[1.1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)]">
      <button
        type="button"
        className={cx(
          "w-full px-4 py-3 text-left transition",
          hasDiff ? "cursor-pointer hover:bg-[var(--surface-panel-muted)]" : "cursor-default",
        )}
        onClick={() => hasDiff && setExpanded((v) => !v)}
        aria-expanded={expanded}
      >
        <div className="flex flex-wrap items-start gap-3">
          <div className="shrink-0">
            <Chip tone={CHANGE_TYPE_TONES[change.change_type]}>
              {formatChangeTypeLabel(change.change_type, t)}
            </Chip>
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium text-[var(--text-primary)]">
                {change.description || t("projectCommon.change.noDescription")}
              </span>
              <span className={`text-xs font-medium ${STATUS_COLORS[change.status]}`}>
                {formatChangeStatusLabel(change.status, t)}
              </span>
            </div>
            <div className="mt-0.5 text-xs text-[var(--text-tertiary)] [overflow-wrap:anywhere]">
              {triggeredByLabel} ·{" "}
              {formatDashboardDateTime(language, change.created_at)}
              {change.project_id
                ? <> · {t("projectCommon.change.projectScope", { projectId: change.project_id })}</>
                : <> · {t("projectCommon.change.platformScope")}</>}
              {change.agent_id && <> · {change.agent_id}</>}
              {change.applied_at && (
                <> · {t("projectCommon.change.appliedAt", { time: formatDashboardDateTime(language, change.applied_at) })}</>
              )}
            </div>
          </div>

          {hasDiff && (
            <span className="mt-1 shrink-0 text-xs text-[var(--text-tertiary)] max-sm:w-full sm:ml-auto">
              {expanded ? `▲ ${t("projectCommon.change.hideDiff")}` : `▼ ${t("projectCommon.change.showDiff")}`}
            </span>
          )}
        </div>
      </button>

      {queenRunHref && (
        <div className="border-t border-[var(--border-subtle)] px-4 py-2">
          <ActionLink href={queenRunHref} variant="inline" className="min-h-11 items-center rounded-[0.65rem] text-xs font-medium md:min-h-0">
            {t("projectCommon.change.openQueenRunDetail")}
          </ActionLink>
        </div>
      )}

      {change.change_type === "business_action" ? (
        <OperationalActionCard change={change} />
      ) : null}

      <GovernedChangeReviewPanel
        change={change}
        projectId={projectId}
        acting={reviewActing}
        actionResult={reviewActionResult}
        actionError={reviewActionError}
        onApprove={onApproveChange}
        onReject={onRejectChange}
      />

      {expanded && hasDiff && (
        <div className="border-t border-[var(--border-subtle)]">
          {hasSkillAssignmentSummary ? (
            <div className="border-b border-[var(--border-subtle)] px-4 py-3">
              <SkillAssignmentAuditSummary change={change} compact />
            </div>
          ) : null}
          <div className="overflow-x-auto bg-[var(--text-primary)]">
            <pre className="whitespace-pre p-4 text-xs leading-5 text-slate-100">
              {renderDiff(change.diff_content!)}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}

function formatChangeTypeLabel(
  changeType: ChangeRecord["change_type"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<ChangeRecord["change_type"], string> = {
    config_update: t("projectCommon.change.type.configUpdate"),
    prompt_update: t("projectCommon.change.type.promptUpdate"),
    prompt_test_review: t("projectCommon.change.type.promptTestReview"),
    memory_promotion: t("projectCommon.change.type.memoryPromotion"),
    skill_update: t("projectCommon.change.type.skillUpdate"),
    skill_install: t("projectCommon.change.type.skillInstall"),
    pipeline_deploy: t("projectCommon.change.type.pipelineDeploy"),
    manual: t("projectCommon.change.type.manual"),
    capability_usage: t("projectCommon.change.type.capabilityUsage"),
    business_action: t("projectCommon.change.type.businessAction"),
  };
  return labels[changeType];
}

function formatChangeStatusLabel(
  status: ChangeRecord["status"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<ChangeRecord["status"], string> = {
    pending: t("projectCommon.change.status.pending"),
    approved: t("projectCommon.change.status.approved"),
    rejected: t("projectCommon.change.status.rejected"),
    applied: t("projectCommon.change.status.applied"),
    failed: t("projectCommon.change.status.failed"),
    suppressed: t("projectCommon.change.status.suppressed"),
  };
  return labels[status];
}

function formatChangeTriggeredByLabel(
  triggeredBy: ChangeRecord["triggered_by"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<ChangeRecord["triggered_by"], string> = {
    admin: t("projectCommon.change.triggeredBy.admin"),
    keeper: t("projectCommon.change.triggeredBy.keeper"),
    pm: t("projectCommon.change.triggeredBy.pm"),
    system: t("projectCommon.change.triggeredBy.system"),
    validator: t("projectCommon.change.triggeredBy.validator"),
  };
  return labels[triggeredBy];
}

function renderDiff(raw: string): React.ReactNode {
  return raw.split("\n").map((line, i) => {
    let color = "text-slate-300";
    if (line.startsWith("+")) color = "text-emerald-300";
    else if (line.startsWith("-")) color = "text-rose-300";
    else if (line.startsWith("@@")) color = "text-sky-300";

    return (
      <span key={i} className={`block font-mono ${color}`}>
        {line || " "}
      </span>
    );
  });
}
