"use client";

import { Chip } from "@/components/ui/chip";
import { Surface } from "@/components/ui/surface";
import { StatusBadge } from "@/components/ui/status-badge";
import { cx } from "@/components/ui/cx";
import type { AgentRunDetail } from "@/types/api";

export function RunDetailPanel({
  run,
  selectedRunId,
  onSelectRun,
  runIds,
}: {
  run: AgentRunDetail | null;
  selectedRunId: string | null;
  onSelectRun: (runId: string) => void;
  runIds: string[];
}) {
  return (
    <div className="space-y-4">
      <Surface className="space-y-4">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Session Runs</div>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            Review each recorded run without leaving the current session context.
          </p>
        </div>

        {runIds.length === 0 ? (
          <p className="text-sm text-[var(--text-secondary)]">No run ids recorded for this session yet.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {runIds.map((runId) => (
              <button
                key={runId}
                type="button"
                onClick={() => onSelectRun(runId)}
                className={cx(
                  "h-8 shrink-0 cursor-pointer rounded-full border px-[11px] font-mono text-[0.78rem] leading-[1.2] shadow-[var(--dashboard-shadow-soft)] transition",
                  selectedRunId === runId
                    ? "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--text-primary)]"
                    : "border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)]",
                )}
              >
                {runId}
              </button>
            ))}
          </div>
        )}
      </Surface>

      {selectedRunId ? (
        <Surface className="space-y-5">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Run Detail</div>
              <div className="mt-1 font-mono text-xs text-[var(--text-secondary)]">{selectedRunId}</div>
            </div>
            {run ? <StatusBadge label={formatRunStatus(run.status)} tone={getRunStatusTone(run.status)} /> : null}
          </div>

          {!run ? (
            <div className="text-sm text-[var(--text-secondary)]">Loading run...</div>
          ) : (
            <>
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                <InfoRow label="Agent" value={run.agent_id} mono />
                <InfoRow label="Role" value={run.role} />
                <InfoRow label="Source" value={run.invocation_source} />
                <InfoRow label="Sender" value={run.sender_name ?? "-"} />
                <InfoRow label="LLM calls" value={String(run.llm_calls)} />
                <InfoRow label="Tool calls" value={String(run.tool_calls)} />
                <InfoRow label="Input tokens" value={String(run.total_input_tokens)} />
                <InfoRow label="Output tokens" value={String(run.total_output_tokens)} />
                <InfoRow label="Duration" value={run.duration_ms != null ? `${run.duration_ms} ms` : "-"} />
                <InfoRow label="Trace" value={run.trace_id ?? "-"} mono />
              </dl>

              {run.error_message ? (
                <Surface tone="tint" padding="compact" className="border-rose-200 shadow-none">
                  <p className="text-sm text-[var(--danger-primary)]">{run.error_message}</p>
                </Surface>
              ) : null}

              <section className="space-y-3">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Events</div>
                  <p className="mt-1 text-sm text-[var(--text-secondary)]">Execution lifecycle and tool activity for this run.</p>
                </div>
                <div className="space-y-3">
                  {run.events.map((event) => {
                    const payload = event.payload ?? {};
                    return (
                      <Surface
                        key={`${event.sequence_no}-${event.event_type}`}
                        tone="muted"
                        padding="compact"
                        className="space-y-3 shadow-none"
                      >
                        <div className="flex flex-wrap items-center gap-2 text-xs">
                          <Chip tone="neutral">#{event.sequence_no}</Chip>
                          <Chip tone="neutral">{event.category}</Chip>
                          <span className="font-medium text-[var(--text-primary)]">{event.event_type}</span>
                          <span className="text-[var(--text-tertiary)]">•</span>
                          <span className="text-[var(--text-secondary)]">{new Date(event.created_at).toLocaleTimeString()}</span>
                        </div>
                        {Object.keys(payload).length > 0 ? (
                          <pre className="overflow-auto rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-3 text-[11px] text-[var(--text-secondary)]">
                            {JSON.stringify(payload, null, 2)}
                          </pre>
                        ) : null}
                      </Surface>
                    );
                  })}
                </div>
              </section>

              <section className="space-y-3">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Spans</div>
                  <p className="mt-1 text-sm text-[var(--text-secondary)]">Trace structure for nested run operations.</p>
                </div>
                <div className="space-y-3">
                  {run.spans.map((span) => (
                    <Surface
                      key={span.span_id}
                      tone="muted"
                      padding="compact"
                      className="space-y-3 shadow-none"
                      style={{ marginLeft: `${indentForSpan(run.spans, span)}rem` }}
                    >
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <Chip tone="neutral">{span.operation}</Chip>
                        <StatusBadge
                          label={span.status === "ok" ? "OK" : span.status}
                          tone={span.status === "ok" ? "success" : "danger"}
                          showDot={false}
                        />
                        <span className="text-[var(--text-secondary)]">{span.duration_ms} ms</span>
                      </div>
                    </Surface>
                  ))}
                </div>
              </section>
            </>
          )}
        </Surface>
      ) : null}
    </div>
  );
}

function InfoRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <dt className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">{label}</dt>
      <dd className={cx("mt-2 break-all text-[var(--text-primary)]", mono ? "font-mono text-xs" : "text-sm")}>{value}</dd>
    </div>
  );
}

function indentForSpan(spans: AgentRunDetail["spans"], span: AgentRunDetail["spans"][number]) {
  let depth = 0;
  let currentParent = span.parent_span_id;
  while (currentParent) {
    const parent = spans.find((candidate) => candidate.span_id === currentParent);
    if (!parent) break;
    depth += 1;
    currentParent = parent.parent_span_id;
  }
  return Math.min(depth, 4) * 1.25;
}

function getRunStatusTone(status: AgentRunDetail["status"]): "success" | "warning" | "danger" {
  if (status === "completed") {
    return "success";
  }
  if (status === "failed") {
    return "danger";
  }
  return "warning";
}

function formatRunStatus(status: AgentRunDetail["status"]): string {
  return status.charAt(0).toUpperCase() + status.slice(1);
}
