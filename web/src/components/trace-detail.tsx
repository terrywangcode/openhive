"use client";

import { Chip } from "@/components/ui/chip";
import { Surface } from "@/components/ui/surface";
import { StatusBadge } from "@/components/ui/status-badge";
import { cx } from "@/components/ui/cx";
import type { TraceDetail } from "@/types/api";

export function TraceDetailPanel({
  trace,
  selectedTraceId,
  onSelectTrace,
  traceIds,
}: {
  trace: TraceDetail | null;
  selectedTraceId: string | null;
  onSelectTrace: (traceId: string) => void;
  traceIds: string[];
}) {
  return (
    <div className="space-y-4">
      <Surface className="space-y-4">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Run Traces</div>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            Compare trace trees and inspect nested span attributes from the same workspace.
          </p>
        </div>

        {traceIds.length === 0 ? (
          <p className="text-sm text-[var(--text-secondary)]">No trace ids recorded for this session yet.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {traceIds.map((traceId) => (
              <button
                key={traceId}
                type="button"
                onClick={() => onSelectTrace(traceId)}
                className={cx(
                  "h-8 shrink-0 cursor-pointer rounded-full border px-[11px] font-mono text-[0.78rem] leading-[1.2] shadow-[var(--dashboard-shadow-soft)] transition",
                  selectedTraceId === traceId
                    ? "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--text-primary)]"
                    : "border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)]",
                )}
              >
                {traceId}
              </button>
            ))}
          </div>
        )}
      </Surface>

      {selectedTraceId ? (
        <Surface className="space-y-5">
          <div>
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Trace Detail</div>
            <div className="mt-1 font-mono text-xs text-[var(--text-secondary)]">{selectedTraceId}</div>
          </div>

          {!trace ? (
            <div className="text-sm text-[var(--text-secondary)]">Loading trace...</div>
          ) : (
            <div className="space-y-3">
              {trace.spans.map((span) => {
                const attributes = span.attributes ?? {};
                return (
                  <Surface
                    key={span.span_id}
                    tone="muted"
                    padding="compact"
                    className="space-y-3 shadow-none"
                    style={{ marginLeft: `${indentForSpan(trace.spans, span)}rem` }}
                  >
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <Chip tone="neutral">{span.operation}</Chip>
                      <StatusBadge
                        label={span.status === "ok" ? "OK" : span.status}
                        tone={span.status === "ok" ? "success" : "danger"}
                        showDot={false}
                      />
                      <span className="text-[var(--text-secondary)]">{span.duration_ms} ms</span>
                      <span className="text-[var(--text-tertiary)]">•</span>
                      <span className="text-[var(--text-secondary)]">{new Date(span.start_time).toLocaleTimeString()}</span>
                    </div>
                    <div className="font-mono text-[11px] text-[var(--text-tertiary)]">{span.span_id}</div>
                    {Object.keys(attributes).length > 0 ? (
                      <pre className="overflow-auto rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-3 text-[11px] text-[var(--text-secondary)]">
                        {JSON.stringify(attributes, null, 2)}
                      </pre>
                    ) : null}
                  </Surface>
                );
              })}
            </div>
          )}
        </Surface>
      ) : null}
    </div>
  );
}

function indentForSpan(spans: TraceDetail["spans"], span: TraceDetail["spans"][number]) {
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
