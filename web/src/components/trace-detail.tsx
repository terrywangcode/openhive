"use client";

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
      <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
        <div className="text-xs font-medium uppercase tracking-wide text-gray-500">Run Traces</div>
        {traceIds.length === 0 ? (
          <p className="mt-3 text-sm text-gray-400">No trace ids recorded for this session yet.</p>
        ) : (
          <div className="mt-4 flex flex-wrap gap-2">
            {traceIds.map((traceId) => (
              <button
                key={traceId}
                type="button"
                onClick={() => onSelectTrace(traceId)}
                className={`rounded-full border px-3 py-1.5 font-mono text-xs transition-colors ${
                  selectedTraceId === traceId
                    ? "border-amber-400 bg-amber-100 text-amber-900"
                    : "border-gray-300 bg-gray-50 text-gray-700 hover:border-gray-400 hover:bg-gray-100"
                }`}
              >
                {traceId}
              </button>
            ))}
          </div>
        )}
      </section>

      {selectedTraceId && (
        <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-xs font-medium uppercase tracking-wide text-gray-500">Run Detail</div>
              <div className="mt-1 font-mono text-xs text-gray-600">{selectedTraceId}</div>
            </div>
          </div>

          {!trace ? (
            <div className="mt-4 text-sm text-gray-400">Loading trace…</div>
          ) : (
            <div className="mt-4 space-y-3">
              {trace.spans.map((span) => (
                (() => {
                  const attributes = span.attributes ?? {};
                  return (
                    <article
                      key={span.span_id}
                      className="rounded-xl border border-gray-200 bg-gray-50 p-3"
                      style={{ marginLeft: `${indentForSpan(trace.spans, span)}rem` }}
                    >
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="rounded-full bg-slate-200 px-2 py-0.5 font-semibold uppercase tracking-wide text-slate-700">
                          {span.operation}
                        </span>
                        <span className={`rounded-full px-2 py-0.5 font-semibold uppercase tracking-wide ${span.status === "ok" ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-700"}`}>
                          {span.status}
                        </span>
                        <span className="text-gray-500">{span.duration_ms} ms</span>
                        <span className="text-gray-300">•</span>
                        <span className="text-gray-500">{new Date(span.start_time).toLocaleTimeString()}</span>
                      </div>
                      <div className="mt-2 font-mono text-[11px] text-gray-500">{span.span_id}</div>
                      {Object.keys(attributes).length > 0 && (
                        <pre className="mt-3 overflow-auto rounded-lg bg-white p-3 text-[11px] text-gray-700">
                          {JSON.stringify(attributes, null, 2)}
                        </pre>
                      )}
                    </article>
                  );
                })()
              ))}
            </div>
          )}
        </section>
      )}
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
