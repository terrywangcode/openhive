"use client";

import { useMemo, useState } from "react";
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

const STATUS_STYLES: Record<PromptTestRecord["status"], string> = {
  pending: "bg-amber-50 text-amber-700 ring-1 ring-amber-200",
  approved: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
  rejected: "bg-rose-50 text-rose-700 ring-1 ring-rose-200",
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
      <aside className="rounded-3xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 px-5 py-5">
          <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
            Review Queue
          </div>
          <h2 className="mt-2 text-xl font-semibold text-slate-900">Prompt decisions</h2>
          <p className="mt-2 text-sm text-slate-500">
            Review shadow runs, inspect changed outputs, then approve or reject the candidate
            prompt.
          </p>
        </div>

        <div className="grid grid-cols-3 gap-2 border-b border-slate-200 px-5 py-4 text-center">
          <MetricChip label="Pending" value={pendingCount} tone="amber" />
          <MetricChip label="Approved" value={approvedCount} tone="emerald" />
          <MetricChip label="Rejected" value={rejectedCount} tone="rose" />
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
                className={`w-full rounded-2xl border px-4 py-4 text-left transition ${
                  isSelected
                    ? "border-slate-900 bg-slate-900 text-white shadow-lg shadow-slate-900/10"
                    : "border-slate-200 bg-slate-50/70 text-slate-700 hover:border-slate-300 hover:bg-white"
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-semibold">{test.forager_id}</div>
                    <div
                      className={`mt-1 text-xs ${isSelected ? "text-slate-300" : "text-slate-500"}`}
                    >
                      {formatDateTime(test.run_at)}
                    </div>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-1 text-[11px] font-medium capitalize ${
                      isSelected ? "bg-white/10 text-white" : STATUS_STYLES[test.status]
                    }`}
                  >
                    {test.status}
                  </span>
                </div>

                <div className="mt-4 grid grid-cols-2 gap-2">
                  <CompactStat
                    label="Diff rate"
                    value={`${rate}%`}
                    muted={isSelected}
                  />
                  <CompactStat
                    label="Changed"
                    value={changed}
                    muted={isSelected}
                  />
                </div>
              </button>
            );
          })}
        </div>
      </aside>

      <section className="space-y-6">
        <div className="rounded-3xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-200 px-6 py-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
                  Decision Flow
                </div>
                <h2 className="mt-2 text-2xl font-semibold text-slate-900">
                  {selectedTest.forager_id}
                </h2>
                <p className="mt-2 text-sm text-slate-500">
                  {selectedTest.status === "pending"
                    ? "Inspect the prompt delta, review changed samples, then decide whether the candidate is safe to promote."
                    : "Review the evidence and recorded outcome for this shadow run."}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`rounded-full px-3 py-1.5 text-sm font-medium capitalize ${STATUS_STYLES[selectedTest.status]}`}
                >
                  {selectedTest.status}
                </span>
                <span className="rounded-full bg-slate-100 px-3 py-1.5 text-sm text-slate-600">
                  Run at {formatDateTime(selectedTest.run_at)}
                </span>
              </div>
            </div>
          </div>

          <div className="grid gap-4 px-6 py-5 md:grid-cols-4">
            <ReviewMetricCard
              label="Changed outputs"
              value={`${selectedTest.diff_count}`}
              hint={`${sampleCount} samples reviewed`}
              accent="amber"
            />
            <ReviewMetricCard
              label="Diff rate"
              value={`${diffRate}%`}
              hint={`${Math.max(selectedTest.total_count - selectedTest.diff_count, 0)} matched outputs`}
              accent="blue"
            />
            <ReviewMetricCard
              label="Shadow samples"
              value={`${sampleCount}`}
              hint="Inputs with production and candidate output pairs"
              accent="emerald"
            />
            <ReviewMetricCard
              label="Decision state"
              value={selectedTest.status}
              hint={selectedTest.status === "pending" ? "Awaiting PM review" : "Decision recorded"}
              accent="slate"
            />
          </div>

          <div className="grid gap-4 px-6 pb-6 xl:grid-cols-2">
            <PromptCard
              eyebrow="Production prompt"
              tone="slate"
              content={selectedTest.production_prompt ?? "(not recorded)"}
            />
            <PromptCard
              eyebrow="Candidate prompt"
              tone="sky"
              content={selectedTest.shadow_prompt}
            />
          </div>
        </div>

        <div className="rounded-3xl border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-6 py-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
                Output Comparison
              </div>
              <h3 className="mt-2 text-lg font-semibold text-slate-900">
                Relevant samples for review
              </h3>
              <p className="mt-1 text-sm text-slate-500">
                Changed samples bubble to the top so approval is grounded in the exact differences
                this prompt introduces.
              </p>
            </div>

            <button
              type="button"
              onClick={() => setShowChangedOnly((value) => !value)}
              className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                showChangedOnly
                  ? "bg-slate-900 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              {showChangedOnly ? "Showing changed only" : "Showing all samples"}
            </button>
          </div>

          <div className="space-y-4 p-6">
            {visibleComparisons.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 px-5 py-8 text-center text-sm text-slate-500">
                No changed samples in this run. Expand to all samples if you want to inspect the full
                review set.
              </div>
            ) : (
              visibleComparisons.map((comparison) => (
                <SampleComparisonCard key={comparison.key} comparison={comparison} />
              ))
            )}
          </div>
        </div>

        <div className="rounded-3xl border border-slate-200 bg-slate-950 px-6 py-5 text-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
                Decision
              </div>
              <h3 className="mt-2 text-lg font-semibold">Approve only after reviewing changed outputs</h3>
              <p className="mt-2 max-w-2xl text-sm text-slate-300">
                Use the candidate prompt diff, the changed samples, and the roll-up metrics above as
                the basis for your decision.
              </p>
            </div>

            {selectedTest.status === "pending" ? (
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => onReject(selectedTest.test_id)}
                  disabled={busy}
                  className="rounded-full border border-white/20 bg-white/5 px-5 py-2.5 text-sm font-medium text-white transition hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Reject candidate
                </button>
                <button
                  type="button"
                  onClick={() => onApprove(selectedTest.test_id)}
                  disabled={busy}
                  className="rounded-full bg-white px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-slate-200 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Approve and promote
                </button>
              </div>
            ) : (
              <div className="rounded-full bg-white/10 px-4 py-2 text-sm text-slate-200">
                Decision already recorded for this prompt test.
              </div>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}

function MetricChip({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: "amber" | "emerald" | "rose";
}) {
  const toneStyles = {
    amber: "bg-amber-50 text-amber-700",
    emerald: "bg-emerald-50 text-emerald-700",
    rose: "bg-rose-50 text-rose-700",
  } as const;

  return (
    <div className={`rounded-2xl px-2 py-3 ${toneStyles[tone]}`}>
      <div className="text-xs font-medium uppercase tracking-wide">{label}</div>
      <div className="mt-1 text-2xl font-semibold">{value}</div>
    </div>
  );
}

function CompactStat({
  label,
  value,
  muted,
}: {
  label: string;
  value: string;
  muted: boolean;
}) {
  return (
    <div className={`rounded-xl px-3 py-2 ${muted ? "bg-white/10" : "bg-white"}`}>
      <div className={`text-[11px] uppercase tracking-wide ${muted ? "text-slate-300" : "text-slate-400"}`}>
        {label}
      </div>
      <div className={`mt-1 text-sm font-semibold ${muted ? "text-white" : "text-slate-900"}`}>
        {value}
      </div>
    </div>
  );
}

function ReviewMetricCard({
  label,
  value,
  hint,
  accent,
}: {
  label: string;
  value: string;
  hint: string;
  accent: "amber" | "blue" | "emerald" | "slate";
}) {
  const accents = {
    amber: "from-amber-100 to-white text-amber-700",
    blue: "from-sky-100 to-white text-sky-700",
    emerald: "from-emerald-100 to-white text-emerald-700",
    slate: "from-slate-200 to-white text-slate-700",
  } as const;

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">{label}</div>
      <div className={`mt-4 rounded-2xl bg-gradient-to-br p-4 ${accents[accent]}`}>
        <div className="text-3xl font-semibold capitalize">{value}</div>
        <div className="mt-2 text-sm text-slate-500">{hint}</div>
      </div>
    </div>
  );
}

function PromptCard({
  eyebrow,
  tone,
  content,
}: {
  eyebrow: string;
  tone: "slate" | "sky";
  content: string;
}) {
  const styles = {
    slate: "border-slate-200 bg-slate-50",
    sky: "border-sky-200 bg-sky-50",
  } as const;

  return (
    <div className={`rounded-3xl border p-5 ${styles[tone]}`}>
      <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">{eyebrow}</div>
      <pre className="mt-4 max-h-80 overflow-auto whitespace-pre-wrap text-sm leading-6 text-slate-700">
        {content}
      </pre>
    </div>
  );
}

function SampleComparisonCard({ comparison }: { comparison: PromptSampleComparison }) {
  return (
    <article
      className={`rounded-3xl border p-5 shadow-sm ${
        comparison.changed
          ? "border-amber-200 bg-amber-50/50"
          : "border-slate-200 bg-white"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm font-semibold text-slate-900">{comparison.key}</div>
        <span
          className={`rounded-full px-3 py-1 text-xs font-medium ${
            comparison.changed
              ? "bg-amber-100 text-amber-700"
              : "bg-slate-100 text-slate-600"
          }`}
        >
          {comparison.changed ? "Changed" : "Matched"}
        </span>
      </div>

      <div className="mt-4 rounded-2xl border border-slate-200 bg-white p-4">
        <div className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">Input context</div>
        <pre className="mt-3 whitespace-pre-wrap text-sm leading-6 text-slate-700">{comparison.input}</pre>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <OutputCard label="Production output" tone="slate" content={comparison.production} />
        <OutputCard label="Candidate output" tone="sky" content={comparison.shadow} />
      </div>
    </article>
  );
}

function OutputCard({
  label,
  tone,
  content,
}: {
  label: string;
  tone: "slate" | "sky";
  content: string;
}) {
  const styles = {
    slate: "border-slate-200 bg-slate-50",
    sky: "border-sky-200 bg-sky-50",
  } as const;

  return (
    <div className={`rounded-2xl border p-4 ${styles[tone]}`}>
      <div className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">{label}</div>
      <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap text-sm leading-6 text-slate-700">
        {content}
      </pre>
    </div>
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
