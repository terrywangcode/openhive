"use client";

import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { RiskyActionDialog } from "@/components/ui/risky-action-dialog";
import { Surface } from "@/components/ui/surface";
import { cx } from "@/components/ui/cx";
import { StatusBadge } from "@/components/ui/status-badge";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import type { PromptTestRecord } from "@/types/api";

type PromptReviewPanelProps = {
  tests: PromptTestRecord[];
  selectedTestId: string | null;
  onSelectTest: (testId: string) => void;
  onApprove: (testId: string) => Promise<unknown> | void;
  onReject: (testId: string) => Promise<unknown> | void;
  busy: boolean;
};

type PromptSampleComparison = {
  key: string;
  input: string;
  production: string;
  shadow: string;
  changed: boolean;
};

const STATUS_TONES: Record<PromptTestRecord["status"], "warning" | "success" | "danger" | "neutral"> = {
  pending: "warning",
  approved: "success",
  rejected: "danger",
  superseded: "neutral",
};

const COUNT_TONES: Record<"pending" | "approved" | "rejected", "warning" | "success" | "danger"> = {
  pending: "warning",
  approved: "success",
  rejected: "danger",
};

export function PromptReviewPanel({
  tests,
  selectedTestId,
  onSelectTest,
  onApprove,
  onReject,
  busy,
}: PromptReviewPanelProps) {
  const [showChangedOnly, setShowChangedOnly] = useState(true);
  const [decisionDialog, setDecisionDialog] = useState<"approve" | "reject" | null>(null);
  const { language, t } = useDashboardLanguage();

  const selectedTest =
    tests.find((test) => test.test_id === selectedTestId) ??
    tests.find((test) => test.status === "pending") ??
    tests[0] ??
    null;

  const pendingCount = tests.filter((test) => test.status === "pending").length;
  const approvedCount = tests.filter((test) => test.status === "approved").length;
  const rejectedCount = tests.filter((test) => test.status === "rejected").length;

  const comparisons = useMemo(
    () => (selectedTest ? buildPromptSampleComparisons(selectedTest, t) : []),
    [selectedTest, t],
  );
  const visibleComparisons = showChangedOnly
    ? comparisons.filter((comparison) => comparison.changed)
    : comparisons;
  const diffRate = selectedTest ? getDiffRate(selectedTest) : 0;
  const sampleCount = comparisons.length;

  if (selectedTest == null) {
    return null;
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[320px_minmax(0,1fr)]">
      <Surface className="overflow-hidden p-0">
        <div className="border-b border-[var(--border-subtle)] px-5 py-5">
          <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
            {t("promptReview.panel.queueEyebrow")}
          </div>
          <h2 className="mt-2 text-xl font-semibold text-[var(--text-primary)]">{t("promptReview.panel.queueTitle")}</h2>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            {t("promptReview.panel.queueDescription")}
          </p>
        </div>

        <div className="grid grid-cols-3 gap-2 border-b border-[var(--border-subtle)] px-5 py-4 text-center">
          <QueueMetric label={t("promptReview.panel.metric.pending")} value={pendingCount} tone={COUNT_TONES.pending} />
          <QueueMetric label={t("promptReview.panel.metric.approved")} value={approvedCount} tone={COUNT_TONES.approved} />
          <QueueMetric label={t("promptReview.panel.metric.rejected")} value={rejectedCount} tone={COUNT_TONES.rejected} />
        </div>

        <div className="max-h-[720px] space-y-2 overflow-y-auto p-3">
          {tests.map((test) => {
            const isSelected = test.test_id === selectedTest.test_id;
            const rate = getDiffRate(test);
            const changed = `${test.diff_count}/${test.total_count || 0}`;
            return (
              <button
                key={test.test_id}
                type="button"
                onClick={() => onSelectTest(test.test_id)}
                className={cx(
                  "w-full cursor-pointer rounded-[1.25rem] border px-4 py-4 text-left transition",
                  isSelected
                    ? "border-[var(--border-strong)] bg-[var(--accent-soft)] shadow-[var(--dashboard-shadow-soft)]"
                    : "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel)]",
                )}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-semibold text-[var(--text-primary)]">{test.pipeline_id}</div>
                    <div className="mt-1 text-xs text-[var(--text-tertiary)]">{formatDateTime(language, test.run_at)}</div>
                  </div>
                  <StatusBadge label={formatStatusLabel(test.status, t)} tone={STATUS_TONES[test.status]} />
                </div>

                <div className="mt-4 grid grid-cols-2 gap-2">
                  <CompactStat label={t("promptReview.panel.metric.diffRate")} value={`${rate}%`} accent={isSelected} />
                  <CompactStat label={t("promptReview.panel.metric.changed")} value={changed} accent={isSelected} />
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
                  {t("promptReview.panel.flowEyebrow")}
                </div>
                <h2 className="mt-2 text-xl font-semibold text-[var(--text-primary)]">
                  {selectedTest.pipeline_id}
                </h2>
                <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
                  {selectedTest.status === "pending"
                    ? t("promptReview.panel.pendingDescription")
                    : t("promptReview.panel.decidedDescription")}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge label={formatStatusLabel(selectedTest.status, t)} tone={STATUS_TONES[selectedTest.status]} />
                <Chip tone="neutral">{t("promptReview.panel.runAt", { time: formatDateTime(language, selectedTest.run_at) })}</Chip>
              </div>
            </div>
          </div>

          <div className="grid gap-4 px-6 py-5 md:grid-cols-4">
            <ReviewMetricCard
              label={t("promptReview.panel.metric.changedOutputs")}
              value={`${selectedTest.diff_count}`}
              hint={t("promptReview.panel.metric.samplesReviewed", { count: sampleCount })}
              tone="warning"
            />
            <ReviewMetricCard
              label={t("promptReview.panel.metric.diffRateLabel")}
              value={`${diffRate}%`}
              hint={t("promptReview.panel.metric.matchedOutputs", { count: Math.max(selectedTest.total_count - selectedTest.diff_count, 0) })}
              tone="info"
            />
            <ReviewMetricCard
              label={t("promptReview.panel.metric.shadowSamples")}
              value={`${sampleCount}`}
              hint={t("promptReview.panel.metric.shadowSamplesHint")}
              tone="success"
            />
            <ReviewMetricCard
              label={t("promptReview.panel.metric.decisionState")}
              value={formatStatusLabel(selectedTest.status, t)}
              hint={selectedTest.status === "pending" ? t("promptReview.panel.metric.awaitingPm") : t("promptReview.panel.metric.recorded")}
              tone="neutral"
            />
          </div>

          <div className="grid gap-4 px-6 pb-6 xl:grid-cols-2">
            <PromptCard eyebrow={t("promptReview.panel.productionPrompt")} tone="default" content={selectedTest.production_prompt ?? t("promptReview.panel.notRecorded")} />
            <PromptCard eyebrow={t("promptReview.panel.candidatePrompt")} tone="tint" content={selectedTest.shadow_prompt} />
          </div>
        </Surface>

        <Surface className="overflow-hidden p-0">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] px-6 py-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
                {t("promptReview.panel.outputEyebrow")}
              </div>
              <h3 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">
                {t("promptReview.panel.outputTitle")}
              </h3>
              <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
                {t("promptReview.panel.outputDescription")}
              </p>
            </div>

            <Button
              type="button"
              size="sm"
              variant={showChangedOnly ? "primary" : "secondary"}
              onClick={() => setShowChangedOnly((value) => !value)}
            >
              {showChangedOnly ? t("promptReview.panel.showChangedOnly") : t("promptReview.panel.showAllSamples")}
            </Button>
          </div>

          <div className="space-y-4 p-6">
            {visibleComparisons.length === 0 ? (
              <Surface tone="muted" padding="compact" className="border-dashed text-center shadow-none">
                <p className="text-sm leading-6 text-[var(--text-secondary)]">
                  {t("promptReview.panel.noChangedSamples")}
                </p>
              </Surface>
            ) : (
              visibleComparisons.map((comparison) => (
                <SampleComparisonCard key={comparison.key} comparison={comparison} />
              ))
            )}
          </div>
        </Surface>

        <Surface tone="tint" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
                {t("promptReview.panel.decisionEyebrow")}
              </div>
              <h3 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">
                {t("promptReview.panel.decisionTitle")}
              </h3>
              <p className="mt-2 max-w-2xl text-sm leading-6 text-[var(--text-secondary)]">
                {t("promptReview.panel.decisionDescription")}
              </p>
            </div>

            {selectedTest.status === "pending" ? (
              <div className="flex flex-wrap gap-3">
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => setDecisionDialog("reject")}
                  disabled={busy}
                >
                  {t("promptReview.panel.reject")}
                </Button>
                <Button
                  type="button"
                  onClick={() => setDecisionDialog("approve")}
                  disabled={busy}
                >
                  {t("promptReview.panel.approve")}
                </Button>
              </div>
            ) : (
              <Chip tone="neutral">{t("promptReview.panel.decisionRecorded")}</Chip>
            )}
          </div>
        </Surface>
      </section>

      {selectedTest.status === "pending" && decisionDialog ? (
        <RiskyActionDialog
          open
          tone={decisionDialog === "approve" ? "approve" : "danger"}
          title={decisionDialog === "approve"
            ? t("promptReview.panel.dialog.approveTitle")
            : t("promptReview.panel.dialog.rejectTitle")}
          description={decisionDialog === "approve"
            ? t("promptReview.panel.dialog.approveDescription")
            : t("promptReview.panel.dialog.rejectDescription")}
          targetLabel={t("promptReview.panel.dialog.targetLabel")}
          targetValue={`${selectedTest.pipeline_id} - ${selectedTest.test_id}`}
          consequences={decisionDialog === "approve"
            ? [
              t("promptReview.panel.dialog.approveImpactPromote"),
              t("promptReview.panel.dialog.approveImpactAudit"),
            ]
            : [
              t("promptReview.panel.dialog.rejectImpactKeepProduction"),
              t("promptReview.panel.dialog.rejectImpactAudit"),
            ]}
          confirmLabel={decisionDialog === "approve"
            ? t("promptReview.panel.approve")
            : t("promptReview.panel.reject")}
          pendingLabel={decisionDialog === "approve"
            ? t("promptReview.panel.dialog.approving")
            : t("promptReview.panel.dialog.rejecting")}
          cancelLabel={t("promptReview.panel.dialog.cancel")}
          onClose={() => setDecisionDialog(null)}
          onConfirm={async () => {
            if (decisionDialog === "approve") {
              await onApprove(selectedTest.test_id);
              return;
            }
            await onReject(selectedTest.test_id);
          }}
        />
      ) : null}
    </div>
  );
}

function QueueMetric({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: "warning" | "success" | "danger";
}) {
  return (
    <Surface tone="muted" padding="compact" className="space-y-1 rounded-[1rem] px-2 py-3 text-center shadow-none">
      <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
        {label}
      </div>
      <div className="flex justify-center">
        <Chip tone={tone}>{value}</Chip>
      </div>
    </Surface>
  );
}

function CompactStat({
  label,
  value,
  accent,
}: {
  label: string;
  value: string;
  accent: boolean;
}) {
  return (
    <div
      className={cx(
        "rounded-[1rem] border px-3 py-2",
        accent
          ? "border-[var(--border-strong)] bg-[var(--surface-panel)]"
          : "border-[var(--border-subtle)] bg-[var(--surface-panel)]/80",
      )}
    >
      <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
        {label}
      </div>
      <div className="mt-1 text-sm font-semibold text-[var(--text-primary)]">{value}</div>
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
  tone: "warning" | "info" | "success" | "neutral";
}) {
  const toneClasses = {
    warning: "bg-amber-50 text-amber-800",
    info: "bg-sky-50 text-sky-800",
    success: "bg-emerald-50 text-emerald-800",
    neutral: "bg-[var(--surface-panel-muted)] text-[var(--text-primary)]",
  } as const;

  return (
    <Surface tone="muted" padding="compact" className="space-y-3 shadow-none">
      <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</div>
      <div className={cx("rounded-[1rem] px-4 py-4", toneClasses[tone])}>
        <div className="text-3xl font-semibold tracking-[-0.03em] capitalize">{value}</div>
        <div className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{hint}</div>
      </div>
    </Surface>
  );
}

function PromptCard({
  eyebrow,
  tone,
  content,
}: {
  eyebrow: string;
  tone: "default" | "tint";
  content: string;
}) {
  return (
    <Surface tone={tone === "tint" ? "tint" : "muted"} className="space-y-4 shadow-none">
      <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">{eyebrow}</div>
      <pre className="max-h-80 overflow-auto whitespace-pre-wrap text-sm leading-6 text-[var(--text-primary)]">
        {content}
      </pre>
    </Surface>
  );
}

function SampleComparisonCard({ comparison }: { comparison: PromptSampleComparison }) {
  const { t } = useDashboardLanguage();

  return (
    <Surface
      tone={comparison.changed ? "tint" : "default"}
      padding="compact"
      className={cx("space-y-4 shadow-none", comparison.changed ? "border-amber-200" : undefined)}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm font-semibold text-[var(--text-primary)]">{comparison.key}</div>
        <Chip tone={comparison.changed ? "warning" : "neutral"}>
          {comparison.changed ? t("promptReview.panel.sample.changed") : t("promptReview.panel.sample.matched")}
        </Chip>
      </div>

      <Surface tone="default" padding="compact" className="space-y-3 shadow-none">
        <div className="text-xs font-semibold uppercase tracking-[0.2em] text-[var(--text-tertiary)]">{t("promptReview.panel.sample.input")}</div>
        <pre className="whitespace-pre-wrap text-sm leading-6 text-[var(--text-primary)]">{comparison.input}</pre>
      </Surface>

      <div className="grid gap-4 xl:grid-cols-2">
        <OutputCard label={t("promptReview.panel.sample.productionOutput")} tone="default" content={comparison.production} />
        <OutputCard label={t("promptReview.panel.sample.candidateOutput")} tone="tint" content={comparison.shadow} />
      </div>
    </Surface>
  );
}

function OutputCard({
  label,
  tone,
  content,
}: {
  label: string;
  tone: "default" | "tint";
  content: string;
}) {
  return (
    <Surface tone={tone === "tint" ? "tint" : "muted"} padding="compact" className="space-y-3 shadow-none">
      <div className="text-xs font-semibold uppercase tracking-[0.2em] text-[var(--text-tertiary)]">{label}</div>
      <pre className="max-h-72 overflow-auto whitespace-pre-wrap text-sm leading-6 text-[var(--text-primary)]">
        {content}
      </pre>
    </Surface>
  );
}

export function buildPromptSampleComparisons(
  test: PromptTestRecord,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): PromptSampleComparison[] {
  const inputs = test.input_sample ?? [];
  const production = test.production_output ?? [];
  const shadow = test.shadow_output ?? [];
  const count = Math.max(inputs.length, production.length, shadow.length);

  return Array.from({ length: count }, (_, index) => {
    const inputValue = formatReviewValue(inputs[index], t);
    const productionValue = formatReviewValue(production[index], t);
    const shadowValue = formatReviewValue(shadow[index], t);
    return {
      key: t("promptReview.panel.sampleKey", { index: index + 1 }),
      input: inputValue,
      production: productionValue,
      shadow: shadowValue,
      changed: productionValue !== shadowValue,
    };
  }).sort((left, right) => Number(right.changed) - Number(left.changed));
}

function formatReviewValue(
  value: unknown,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  if (value == null) {
    return t("promptReview.panel.notAvailable");
  }
  if (typeof value === "string") {
    return value;
  }
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function getDiffRate(test: PromptTestRecord): number {
  if (test.total_count <= 0) {
    return 0;
  }
  return Math.round((test.diff_count / test.total_count) * 100);
}

function formatDateTime(language: string, value: string): string {
  return formatDashboardDateTime(language === "zh-CN" ? "zh-CN" : "en", value);
}

function formatStatusLabel(
  status: PromptTestRecord["status"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  if (status === "pending") {
    return t("promptReview.status.pending");
  }
  if (status === "approved") {
    return t("promptReview.status.approved");
  }
  if (status === "superseded") {
    return t("promptReview.status.superseded");
  }
  return t("promptReview.status.rejected");
}
