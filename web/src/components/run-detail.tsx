"use client";

import { Chip } from "@/components/ui/chip";
import { Surface } from "@/components/ui/surface";
import { StatusBadge } from "@/components/ui/status-badge";
import { cx } from "@/components/ui/cx";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { translateDashboardText } from "@/lib/dashboard-language";
import { formatDashboardTime, formatDashboardNumber } from "@/lib/dashboard-format";
import type { AgentRunDetail } from "@/types/api";

export function RunDetailPanel({
  run,
  selectedRunId,
  onSelectRun,
  runIds,
  context = "session",
}: {
  run: AgentRunDetail | null;
  selectedRunId: string | null;
  onSelectRun: (runId: string) => void;
  runIds: string[];
  context?: "session" | "project";
}) {
  const { language, t } = useDashboardLanguage();
  const isProjectContext = context === "project";

  return (
    <div className="space-y-4">
      <Surface className="space-y-4">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {isProjectContext ? t("runDetail.projectRun") : t("runDetail.sessionRuns")}
          </div>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            {isProjectContext ? t("runDetail.projectRunDescription") : t("runDetail.sessionRunsDescription")}
          </p>
        </div>

        {runIds.length === 0 ? (
          <p className="text-sm text-[var(--text-secondary)]">
            {isProjectContext ? t("runDetail.noProjectRun") : t("runDetail.noRunIds")}
          </p>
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
              <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{t("runDetail.title")}</div>
              <div className="mt-1 font-mono text-xs text-[var(--text-secondary)]">{selectedRunId}</div>
            </div>
            {run ? <StatusBadge label={formatRunStatus(run.status, language)} tone={getRunStatusTone(run.status)} /> : null}
          </div>

          {!run ? (
            <div className="text-sm text-[var(--text-secondary)]">{t("runDetail.loading")}</div>
          ) : (
            <>
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                <InfoRow label={t("runDetail.agent")} value={run.agent_id} mono />
                <InfoRow label={t("runDetail.role")} value={run.role} />
                <InfoRow label={t("runDetail.source")} value={run.invocation_source} />
                <InfoRow label={t("runDetail.sender")} value={run.sender_name ?? t("runDetail.unknownSender")} />
                <InfoRow label={t("runDetail.llmCalls")} value={formatDashboardNumber(language, run.llm_calls)} />
                <InfoRow label={t("runDetail.toolCalls")} value={formatDashboardNumber(language, run.tool_calls)} />
                <InfoRow label={t("runDetail.inputTokens")} value={formatDashboardNumber(language, run.total_input_tokens)} />
                <InfoRow label={t("runDetail.outputTokens")} value={formatDashboardNumber(language, run.total_output_tokens)} />
                <InfoRow
                  label={t("runDetail.duration")}
                  value={run.duration_ms != null
                    ? `${formatDashboardNumber(language, run.duration_ms)} ${t("runDetail.milliseconds")}`
                    : t("runDetail.none")}
                />
                <InfoRow label={t("runDetail.trace")} value={run.trace_id ?? t("runDetail.none")} mono />
              </dl>

              {run.error_message ? (
                <Surface tone="tint" padding="compact" className="border-rose-200 shadow-none">
                  <p className="text-sm text-[var(--danger-primary)]">{run.error_message}</p>
                </Surface>
              ) : null}

              <section className="space-y-3">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{t("runDetail.events")}</div>
                  <p className="mt-1 text-sm text-[var(--text-secondary)]">{t("runDetail.eventsDescription")}</p>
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
                          <span className="text-[var(--text-secondary)]">{formatDashboardTime(language, event.created_at)}</span>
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
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{t("runDetail.spans")}</div>
                  <p className="mt-1 text-sm text-[var(--text-secondary)]">{t("runDetail.spansDescription")}</p>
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
                          label={span.status === "ok" ? t("runDetail.ok") : span.status}
                          tone={span.status === "ok" ? "success" : "danger"}
                          showDot={false}
                        />
                        <span className="text-[var(--text-secondary)]">
                          {formatDashboardNumber(language, span.duration_ms)} {t("runDetail.milliseconds")}
                        </span>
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

function formatRunStatus(status: AgentRunDetail["status"], language: "en" | "zh-CN"): string {
  const keyMap: Record<AgentRunDetail["status"], "runDetail.status.completed" | "runDetail.status.failed" | "runDetail.status.running"> = {
    completed: "runDetail.status.completed",
    failed: "runDetail.status.failed",
    running: "runDetail.status.running",
  };
  return translateDashboardText(language, keyMap[status]);
}
