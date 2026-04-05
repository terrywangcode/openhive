"use client";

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
      <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
        <div className="text-xs font-medium uppercase tracking-wide text-gray-500">Session Runs</div>
        {runIds.length === 0 ? (
          <p className="mt-3 text-sm text-gray-400">No run ids recorded for this session yet.</p>
        ) : (
          <div className="mt-4 flex flex-wrap gap-2">
            {runIds.map((runId) => (
              <button
                key={runId}
                type="button"
                onClick={() => onSelectRun(runId)}
                className={`rounded-full border px-3 py-1.5 font-mono text-xs transition-colors ${
                  selectedRunId === runId
                    ? "border-emerald-400 bg-emerald-100 text-emerald-900"
                    : "border-gray-300 bg-gray-50 text-gray-700 hover:border-gray-400 hover:bg-gray-100"
                }`}
              >
                {runId}
              </button>
            ))}
          </div>
        )}
      </section>

      {selectedRunId && (
        <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="text-xs font-medium uppercase tracking-wide text-gray-500">Run Detail</div>
              <div className="mt-1 font-mono text-xs text-gray-600">{selectedRunId}</div>
            </div>
            {run && (
              <span
                className={`rounded-full px-2 py-1 text-[11px] font-semibold uppercase tracking-wide ${
                  run.status === "completed"
                    ? "bg-emerald-100 text-emerald-800"
                    : run.status === "failed"
                      ? "bg-red-100 text-red-700"
                      : "bg-amber-100 text-amber-800"
                }`}
              >
                {run.status}
              </span>
            )}
          </div>

          {!run ? (
            <div className="mt-4 text-sm text-gray-400">Loading run…</div>
          ) : (
            <div className="mt-4 space-y-5">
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

              {run.error_message && (
                <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                  {run.error_message}
                </div>
              )}

              <section>
                <div className="text-xs font-medium uppercase tracking-wide text-gray-500">Events</div>
                <div className="mt-3 space-y-3">
                  {run.events.map((event) => (
                    (() => {
                      const payload = event.payload ?? {};
                      return (
                        <article
                          key={`${event.sequence_no}-${event.event_type}`}
                          className="rounded-xl border border-gray-200 bg-gray-50 p-3"
                        >
                          <div className="flex flex-wrap items-center gap-2 text-xs">
                            <span className="rounded-full bg-slate-200 px-2 py-0.5 font-semibold uppercase tracking-wide text-slate-700">
                              #{event.sequence_no}
                            </span>
                            <span className="rounded-full bg-gray-200 px-2 py-0.5 font-semibold uppercase tracking-wide text-gray-700">
                              {event.category}
                            </span>
                            <span className="font-medium text-gray-700">{event.event_type}</span>
                            <span className="text-gray-300">•</span>
                            <span className="text-gray-500">{new Date(event.created_at).toLocaleTimeString()}</span>
                          </div>
                          {Object.keys(payload).length > 0 && (
                            <pre className="mt-3 overflow-auto rounded-lg bg-white p-3 text-[11px] text-gray-700">
                              {JSON.stringify(payload, null, 2)}
                            </pre>
                          )}
                        </article>
                      );
                    })()
                  ))}
                </div>
              </section>

              <section>
                <div className="text-xs font-medium uppercase tracking-wide text-gray-500">Spans</div>
                <div className="mt-3 space-y-3">
                  {run.spans.map((span) => (
                    <article
                      key={span.span_id}
                      className="rounded-xl border border-gray-200 bg-gray-50 p-3"
                      style={{ marginLeft: `${indentForSpan(run.spans, span)}rem` }}
                    >
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="rounded-full bg-slate-200 px-2 py-0.5 font-semibold uppercase tracking-wide text-slate-700">
                          {span.operation}
                        </span>
                        <span className="text-gray-500">{span.duration_ms} ms</span>
                      </div>
                    </article>
                  ))}
                </div>
              </section>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

function InfoRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-gray-500">{label}</dt>
      <dd className={`mt-1 break-all text-gray-900 ${mono ? "font-mono text-xs" : ""}`}>{value}</dd>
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
