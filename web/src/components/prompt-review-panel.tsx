"use client";

import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { Surface } from "@/components/ui/surface";
import { cx } from "@/components/ui/cx";
import { StatusBadge } from "@/components/ui/status-badge";
import type { PromptTestRecord } from "@/types/api";

type PromptReviewPanelProps = {
  tests: PromptTestRecord[];
  selectedTestId: string | null;
  onSelectTest: (testId: string) => void;
  onApprove: (testId: string) => void;
  onReject: (testId: string) => void;
  busy: boolean;
};

type PromptSampleComparison = {
  key: string;
  input: string;
  production: string;
  shadow: string;
  changed: boolean;
};

const STATUS_TONES: Record<PromptTestRecord["status"], "warning" | "success" | "danger"> = {
  pending: "warning",
  approved: "success",
  rejected: "danger",
};

const COUNT_TONES: Record<PromptTestRecord["status"], "warning" | "success" | "danger"> = {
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

  const selectedTest =
    tests.find((test) => test.test_id === selectedTestId) ??
    tests.find((test) => test.status === "pending") ??
    tests[0] ??
    null;

  const pendingCount = tests.filter((test) => test.status === "pending").length;
  const approvedCount = tests.filter((test) => test.status === "approved").length;
  const rejectedCount = tests.filter((test) => test.status === "rejected").length;

  const comparisons = useMemo(
    () => (selectedTest ? buildPromptSampleComparisons(selectedTest) : []),
    [selectedTest],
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
            Review Queue
          </div>
          <h2 className="mt-2 text-xl font-semibold text-[var(--text-primary)]">Prompt decisions</h2>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            Review shadow runs, inspect changed outputs, then approve or reject the candidate
            prompt.
          </p>
        </div>

        <div className="grid grid-cols-3 gap-2 border-b border-[var(--border-subtle)] px-5 py-4 text-center">
          <QueueMetric label="Pending" value={pendingCount} tone={COUNT_TONES.pending} />
          <QueueMetric label="Approved" value={approvedCount} tone={COUNT_TONES.approved} />
          <QueueMetric label="Rejected" value={rejectedCount} tone={COUNT_TONES.rejected} />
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
                    <div className="truncate text-sm font-semibold text-[var(--text-primary)]">{test.forager_id}</div>
                    <div className="mt-1 text-xs text-[var(--text-tertiary)]">{formatDateTime(test.run_at)}</div>
                  </div>
                  <StatusBadge label={formatStatusLabel(test.status)} tone={STATUS_TONES[test.status]} />
                </div>

                <div className="mt-4 grid grid-cols-2 gap-2">
                  <CompactStat label="Diff rate" value={`${rate}%`} accent={isSelected} />
                  <CompactStat label="Changed" value={changed} accent={isSelected} />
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
                  Decision Flow
                </div>
                <h2 className="mt-2 text-xl font-semibold text-[var(--text-primary)]">
                  {selectedTest.forager_id}
                </h2>
                <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
                  {selectedTest.status === "pending"
                    ? "Inspect the prompt delta, review changed samples, then decide whether the candidate is safe to promote."
                    : "Review the evidence and recorded outcome for this shadow run."}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge label={formatStatusLabel(selectedTest.status)} tone={STATUS_TONES[selectedTest.status]} />
                <Chip tone="neutral">Run at {formatDateTime(selectedTest.run_at)}</Chip>
              </div>
            </div>
          </div>

          <div className="grid gap-4 px-6 py-5 md:grid-cols-4">
            <ReviewMetricCard
              label="Changed outputs"
              value={`${selectedTest.diff_count}`}
              hint={`${sampleCount} samples reviewed`}
              tone="warning"
            />
            <ReviewMetricCard
              label="Diff rate"
              value={`${diffRate}%`}
              hint={`${Math.max(selectedTest.total_count - selectedTest.diff_count, 0)} matched outputs`}
              tone="info"
            />
            <ReviewMetricCard
              label="Shadow samples"
              value={`${sampleCount}`}
              hint="Inputs with production and candidate output pairs"
              tone="success"
            />
            <ReviewMetricCard
              label="Decision state"
              value={formatStatusLabel(selectedTest.status)}
              hint={selectedTest.status === "pending" ? "Awaiting PM review" : "Decision recorded"}
              tone="neutral"
            />
          </div>

          <div className="grid gap-4 px-6 pb-6 xl:grid-cols-2">
            <PromptCard eyebrow="Production prompt" tone="default" content={selectedTest.production_prompt ?? "(not recorded)"} />
            <PromptCard eyebrow="Candidate prompt" tone="tint" content={selectedTest.shadow_prompt} />
          </div>
        </Surface>

        <Surface className="overflow-hidden p-0">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] px-6 py-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
                Output Comparison
              </div>
              <h3 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">
                Relevant samples for review
              </h3>
              <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
                Changed samples bubble to the top so approval is grounded in the exact differences
                this prompt introduces.
              </p>
            </div>

            <Button
              type="button"
              size="sm"
              variant={showChangedOnly ? "primary" : "secondary"}
              onClick={() => setShowChangedOnly((value) => !value)}
            >
              {showChangedOnly ? "Showing changed only" : "Showing all samples"}
            </Button>
          </div>

          <div className="space-y-4 p-6">
            {visibleComparisons.length === 0 ? (
              <Surface tone="muted" padding="compact" className="border-dashed text-center shadow-none">
                <p className="text-sm leading-6 text-[var(--text-secondary)]">
                  No changed samples in this run. Expand to all samples if you want to inspect the
                  full review set.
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
                Decision
              </div>
              <h3 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">
                Approve only after reviewing changed outputs
              </h3>
              <p className="mt-2 max-w-2xl text-sm leading-6 text-[var(--text-secondary)]">
                Use the candidate prompt diff, the changed samples, and the roll-up metrics above as
                the basis for your decision.
              </p>
            </div>

            {selectedTest.status === "pending" ? (
              <div className="flex flex-wrap gap-3">
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => onReject(selectedTest.test_id)}
                  disabled={busy}
                >
                  Reject candidate
                </Button>
                <Button
                  type="button"
                  onClick={() => onApprove(selectedTest.test_id)}
                  disabled={busy}
                >
                  Approve and promote
                </Button>
              </div>
            ) : (
              <Chip tone="neutral">Decision already recorded for this prompt test.</Chip>
            )}
          </div>
        </Surface>
      </section>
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
  return (
    <Surface
      tone={comparison.changed ? "tint" : "default"}
      padding="compact"
      className={cx("space-y-4 shadow-none", comparison.changed ? "border-amber-200" : undefined)}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm font-semibold text-[var(--text-primary)]">{comparison.key}</div>
        <Chip tone={comparison.changed ? "warning" : "neutral"}>
          {comparison.changed ? "Changed" : "Matched"}
        </Chip>
      </div>

      <Surface tone="default" padding="compact" className="space-y-3 shadow-none">
        <div className="text-xs font-semibold uppercase tracking-[0.2em] text-[var(--text-tertiary)]">Input context</div>
        <pre className="whitespace-pre-wrap text-sm leading-6 text-[var(--text-primary)]">{comparison.input}</pre>
      </Surface>

      <div className="grid gap-4 xl:grid-cols-2">
        <OutputCard label="Production output" tone="default" content={comparison.production} />
        <OutputCard label="Candidate output" tone="tint" content={comparison.shadow} />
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

export function buildPromptSampleComparisons(test: PromptTestRecord): PromptSampleComparison[] {
  const inputs = test.input_sample ?? [];
  const production = test.production_output ?? [];
  const shadow = test.shadow_output ?? [];
  const count = Math.max(inputs.length, production.length, shadow.length);

  return Array.from({ length: count }, (_, index) => {
    const inputValue = formatReviewValue(inputs[index]);
    const productionValue = formatReviewValue(production[index]);
    const shadowValue = formatReviewValue(shadow[index]);
    return {
      key: `Sample ${index + 1}`,
      input: inputValue,
      production: productionValue,
      shadow: shadowValue,
      changed: productionValue !== shadowValue,
    };
  }).sort((left, right) => Number(right.changed) - Number(left.changed));
}

function formatReviewValue(value: unknown): string {
  if (value == null) {
    return "(not available)";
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

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString();
}

function formatStatusLabel(status: PromptTestRecord["status"]): string {
  return status.charAt(0).toUpperCase() + status.slice(1);
}
