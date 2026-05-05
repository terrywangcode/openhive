"use client";

import { useState } from "react";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { RiskyActionDialog } from "@/components/ui/risky-action-dialog";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ChangeDecisionResult, ChangeRecord } from "@/types/api";

type GovernedChangeReviewPanelProps = {
  change: ChangeRecord;
  projectId?: string | null;
  acting?: boolean;
  actionResult?: ChangeDecisionResult | null;
  actionError?: string | null;
  onApprove?: (() => void) | undefined;
  onReject?: (() => void) | undefined;
};

export function GovernedChangeReviewPanel({
  change,
  projectId,
  acting = false,
  actionResult = null,
  actionError = null,
  onApprove,
  onReject,
}: GovernedChangeReviewPanelProps) {
  const [decisionDialog, setDecisionDialog] = useState<"approve" | "reject" | null>(null);
  const { t } = useDashboardLanguage();
  const reviewable = (change.status === "pending" || change.status === "failed") && (!!onApprove || !!onReject);
  const targetProjectId = projectId ?? change.project_id ?? null;
  const auditHref = targetProjectId
    ? `/audit?scope=project&projectId=${encodeURIComponent(targetProjectId)}&changeId=${encodeURIComponent(change.change_id)}`
    : null;

  if (!reviewable && !actionResult && !actionError) {
    return null;
  }

  return (
    <div className="space-y-3 border-t border-[var(--border-subtle)] px-4 py-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-2xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("projectCommon.change.review.title")}
          </p>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            {change.status === "failed" && reviewable
              ? t("projectCommon.change.review.failedDescription")
              : reviewable
                ? t("projectCommon.change.review.pendingDescription")
                : t("projectCommon.change.review.closedDescription")}
          </p>
        </div>
        {auditHref ? (
          <ActionLink href={auditHref} variant="subtle">
            {t("projectCommon.change.review.openAudit")}
          </ActionLink>
        ) : null}
      </div>

      {actionResult ? (
        <div className={`rounded-[1rem] border px-4 py-3 text-sm ${
          actionResult.result_status === "failed"
            ? "border-rose-200 bg-rose-50 text-rose-700"
            : actionResult.result_status === "rejected"
              ? "border-slate-200 bg-slate-50 text-slate-700"
              : "border-emerald-200 bg-emerald-50 text-emerald-900"
        }`}>
          {actionResult.message}
        </div>
      ) : null}

      {actionError ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {actionError}
        </div>
      ) : null}

      {reviewable ? (
        <div className="flex flex-wrap gap-2">
          {onApprove ? (
            <Button type="button" variant="primary" size="sm" disabled={acting} onClick={() => setDecisionDialog("approve")}>
              {change.status === "failed"
                ? t("projectCommon.change.review.retry")
                : t("projectCommon.change.review.approve")}
            </Button>
          ) : null}
          {onReject ? (
            <Button type="button" variant="secondary" size="sm" disabled={acting} onClick={() => setDecisionDialog("reject")}>
              {t("projectCommon.change.review.reject")}
            </Button>
          ) : null}
        </div>
      ) : null}

      {reviewable && decisionDialog ? (
        <RiskyActionDialog
          open
          tone={decisionDialog === "approve" ? "approve" : "danger"}
          title={decisionDialog === "approve"
            ? (change.status === "failed"
              ? t("projectCommon.change.review.dialog.retryTitle")
              : t("projectCommon.change.review.dialog.approveTitle"))
            : t("projectCommon.change.review.dialog.rejectTitle")}
          description={decisionDialog === "approve"
            ? (change.status === "failed"
              ? t("projectCommon.change.review.dialog.retryDescription")
              : t("projectCommon.change.review.dialog.approveDescription"))
            : t("projectCommon.change.review.dialog.rejectDescription")}
          targetLabel={t("projectCommon.change.review.dialog.targetLabel")}
          targetValue={change.change_id}
          consequences={decisionDialog === "approve"
            ? [
              change.status === "failed"
                ? t("projectCommon.change.review.dialog.retryImpactApply")
                : t("projectCommon.change.review.dialog.approveImpactApply"),
              t("projectCommon.change.review.dialog.approveImpactAudit"),
            ]
            : [
              t("projectCommon.change.review.dialog.rejectImpactHold"),
              t("projectCommon.change.review.dialog.rejectImpactAudit"),
            ]}
          confirmLabel={decisionDialog === "approve"
            ? (change.status === "failed"
              ? t("projectCommon.change.review.retry")
              : t("projectCommon.change.review.approve"))
            : t("projectCommon.change.review.reject")}
          pendingLabel={decisionDialog === "approve"
            ? (change.status === "failed"
              ? t("projectCommon.change.review.dialog.retrying")
              : t("projectCommon.change.review.dialog.approving"))
            : t("projectCommon.change.review.dialog.rejecting")}
          cancelLabel={t("projectCommon.change.review.dialog.cancel")}
          onClose={() => setDecisionDialog(null)}
          onConfirm={() => {
            if (decisionDialog === "approve") {
              onApprove?.();
            } else {
              onReject?.();
            }
          }}
        />
      ) : null}
    </div>
  );
}
