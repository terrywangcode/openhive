import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { Surface } from "@/components/ui/surface";
import { StatusBadge } from "@/components/ui/status-badge";
import { summarizeDevTaskRuntimeEvent } from "@/lib/dev-task-runtime-events";
import type {
  DevTaskRuntimeEventInfo,
  JsonMap,
  packages__shared__api_types__DevTaskArtifactContent as DevTaskArtifactContent,
  packages__shared__api_types__DevTaskArtifactInfo as DevTaskArtifactInfo,
  packages__shared__api_types__DevTaskInfo as DevTaskInfo,
} from "@/types/api";

type DevTaskReviewPanelProps = {
  tasks: DevTaskInfo[];
  selectedTaskId: string | null;
  onSelectTask: (taskId: string) => void;
  artifacts: DevTaskArtifactInfo[];
  summaryArtifact: DevTaskArtifactContent | null;
  patchArtifact: DevTaskArtifactContent | null;
  runtimeEvents: DevTaskRuntimeEventInfo[];
  busy: boolean;
  onApprove: (taskId: string) => void;
  onReject: (taskId: string) => void;
};

export function DevTaskReviewPanel({
  tasks,
  selectedTaskId,
  onSelectTask,
  artifacts,
  summaryArtifact,
  patchArtifact,
  runtimeEvents,
  busy,
  onApprove,
  onReject,
}: DevTaskReviewPanelProps) {
  const selectedTask =
    tasks.find((task) => task.id === selectedTaskId) ??
    selectDefaultTask(tasks) ??
    null;

  if (selectedTask == null) {
    return (
      <EmptyState
        title="No dev tasks available"
        description="Keeper-backed sandbox tasks will appear here after a project starts using the sandbox flow."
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
  const testSummary = getString(selectedTask.test_summary, "summary");

  return (
    <div className="grid gap-6 xl:grid-cols-[320px_minmax(0,1fr)]">
      <Surface className="overflow-hidden p-0">
        <div className="border-b border-[var(--border-subtle)] px-5 py-5">
          <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
            Review Queue
          </div>
          <h2 className="mt-2 text-xl font-semibold text-[var(--text-primary)]">Dev task review</h2>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            Inspect sandbox-backed coding tasks, verify the generated evidence, and record an explicit
            PM approval or rejection before code is applied.
          </p>
        </div>

        <div className="grid grid-cols-3 gap-2 border-b border-[var(--border-subtle)] px-5 py-4 text-center">
          <QueueMetric label="Queued" value={queuedCount} tone="neutral" />
          <QueueMetric label="Running" value={runningCount} tone="warning" />
          <QueueMetric label="Review" value={reviewCount} tone="info" />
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
                  <StatusBadge label={formatStatusLabel(task.status)} tone={statusTone(task.status)} />
                </div>

                <div className="mt-3 text-sm text-[var(--text-secondary)]">{formatDateTime(task.created_at)}</div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Chip tone="neutral">{task.backend}</Chip>
                  <Chip tone={changedCount > 0 ? "warning" : "neutral"}>
                    {changedCount} changed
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
                  Selected Task
                </div>
                <h2 className="mt-2 text-xl font-semibold text-[var(--text-primary)]">{selectedTask.task_type}</h2>
                <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
                  {selectedTask.prompt}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge label={formatStatusLabel(selectedTask.status)} tone={statusTone(selectedTask.status)} />
                <Chip tone="neutral">{selectedTask.backend}</Chip>
                <Chip tone="neutral">{selectedTask.network_mode}</Chip>
              </div>
            </div>
          </div>

          <div className="grid gap-4 px-6 py-5 md:grid-cols-4">
            <ReviewMetricCard
              label="Changed files"
              value={String(changedFiles.length)}
              hint={changedFiles.length > 0 ? "Patch impact captured" : "No patch recorded yet"}
              tone={changedFiles.length > 0 ? "warning" : "neutral"}
            />
            <ReviewMetricCard
              label="Artifacts"
              value={String(artifactCount)}
              hint="Summary, patch, and test outputs"
              tone={artifactCount > 0 ? "info" : "neutral"}
            />
            <ReviewMetricCard
              label="Requested by"
              value={selectedTask.requested_by}
              hint={selectedTask.requested_via_agent_id}
              tone="neutral"
            />
            <ReviewMetricCard
              label="Created"
              value={formatCompactDateTime(selectedTask.created_at)}
              hint={selectedTask.runtime?.execution_class ?? "Runtime not attached"}
              tone="neutral"
            />
          </div>

          <div className="grid gap-4 px-6 pb-6 xl:grid-cols-2">
            <DetailListCard
              title="Acceptance criteria"
              items={acceptanceCriteria}
              emptyCopy="No acceptance criteria were recorded for this task."
            />
            <DetailListCard
              title="Target paths"
              items={targetPaths}
              emptyCopy="This task did not declare explicit target paths."
              mono
            />
          </div>

          <div className="grid gap-4 border-t border-[var(--border-subtle)] px-6 py-5 xl:grid-cols-2">
            <DetailListCard
              title="Changed files"
              items={changedFiles}
              emptyCopy="No changed files have been recorded yet."
              mono
            />
            <Surface tone="muted" padding="compact" className="space-y-3 shadow-none">
              <div>
                <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  Latest summary
                </div>
                <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
                  {latestSummary ?? "No roll-up summary is available yet."}
                </p>
              </div>
              {testSummary ? (
                <div>
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                    Test summary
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
              Evidence
            </div>
            <h3 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">Artifact previews</h3>
            <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
              Review the generated summary and patch output before deciding whether the workspace change is safe to apply.
            </p>
          </div>

          <div className="grid gap-4 p-6 xl:grid-cols-2">
            <ArtifactPreviewCard
              title="Summary"
              artifact={summaryArtifact}
              emptyCopy="No summary artifact is available for this task yet."
            />
            <ArtifactPreviewCard
              title="Patch preview"
              artifact={patchArtifact}
              emptyCopy="No patch artifact is available for this task yet."
              mono
            />
          </div>

          <div className="border-t border-[var(--border-subtle)] px-6 py-5">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              Artifact inventory
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              {artifacts.length > 0 ? (
                artifacts.map((artifact) => (
                  <Chip key={artifact.artifact_id} tone="neutral">
                    {artifact.kind}
                  </Chip>
                ))
              ) : (
                <p className="text-sm text-[var(--text-secondary)]">No artifacts have been published yet.</p>
              )}
            </div>
          </div>
        </Surface>

        <Surface className="overflow-hidden p-0">
          <div className="border-b border-[var(--border-subtle)] px-6 py-4">
            <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
              Runtime
            </div>
            <h3 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">Recent runtime events</h3>
          </div>

          <div className="space-y-3 p-6">
            {runtimeEvents.length > 0 ? (
              runtimeEvents.slice(-8).map((event) => (
                <div
                  key={`${event.event_kind}-${event.sequence_no}`}
                  className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="text-sm font-medium text-[var(--text-primary)]">
                      {summarizeDevTaskRuntimeEvent(event)}
                    </div>
                    <div className="font-mono text-[11px] text-[var(--text-tertiary)]">
                      #{event.sequence_no} · {formatDateTime(event.created_at)}
                    </div>
                  </div>
                </div>
              ))
            ) : (
              <p className="text-sm text-[var(--text-secondary)]">No runtime events have been recorded yet.</p>
            )}
          </div>
        </Surface>

        <Surface tone="tint" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-[0.24em] text-[var(--text-tertiary)]">
                Decision
              </div>
              <h3 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">Approval gate</h3>
              <p className="mt-2 max-w-2xl text-sm leading-6 text-[var(--text-secondary)]">
                Only approve a task after the summary, patch preview, changed files, and runtime evidence look correct for this project.
              </p>
            </div>

            {selectedTask.status === "awaiting_approval" ? (
              <div className="flex flex-wrap gap-3">
                <Button type="button" variant="secondary" disabled={busy} onClick={() => onReject(selectedTask.id)}>
                  Reject patch
                </Button>
                <Button type="button" disabled={busy} onClick={() => onApprove(selectedTask.id)}>
                  Approve patch
                </Button>
              </div>
            ) : (
              <StatusBadge label={formatStatusLabel(selectedTask.status)} tone={statusTone(selectedTask.status)} />
            )}
          </div>
        </Surface>
      </section>
    </div>
  );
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
          {artifact.encoding === "utf-8" ? artifact.content : "Binary artifact content is encoded as base64."}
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

function formatStatusLabel(status: string): string {
  return status.replaceAll("_", " ");
}

function formatDateTime(value: string): string {
  return new Intl.DateTimeFormat("en", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatCompactDateTime(value: string): string {
  return new Intl.DateTimeFormat("en", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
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
