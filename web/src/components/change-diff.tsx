"use client";

import { useState } from "react";
import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { cx } from "@/components/ui/cx";
import type { ChangeRecord } from "@/types/api";

const CHANGE_TYPE_TONES: Record<ChangeRecord["change_type"], "info" | "accent" | "warning" | "neutral"> = {
  config_update: "info",
  prompt_update: "accent",
  skill_update: "info",
  skill_install: "accent",
  forager_deploy: "warning",
  manual: "neutral",
};

const STATUS_COLORS: Record<ChangeRecord["status"], string> = {
  pending: "text-[var(--warning-primary)]",
  approved: "text-emerald-700",
  rejected: "text-[var(--danger-primary)]",
  applied: "text-[var(--text-secondary)]",
  failed: "text-[var(--danger-primary)]",
  suppressed: "text-amber-700",
};

const TRIGGERED_BY_LABELS: Record<ChangeRecord["triggered_by"], string> = {
  keeper: "Keeper",
  pm: "PM",
  system: "System",
  validator: "Validator",
};

interface ChangeDiffProps {
  change: ChangeRecord;
}

export function ChangeDiff({ change }: ChangeDiffProps) {
  const [expanded, setExpanded] = useState(false);
  const hasDiff = !!change.diff_content;
  const triggeredByLabel = (
    change.agent_id === "queen:__platform__"
      ? "Queen"
      : TRIGGERED_BY_LABELS[change.triggered_by]
  );
  const queenRunHref = (
    change.agent_id === "queen:__platform__" && change.related_run_id
      ? `/admin?queenRun=${encodeURIComponent(change.related_run_id)}`
      : null
  );

  return (
    <div className="overflow-hidden rounded-[1.1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)]">
      <button
        type="button"
        className={cx(
          "w-full px-4 py-3 text-left transition",
          hasDiff ? "cursor-pointer hover:bg-[var(--surface-panel-muted)]" : "cursor-default",
        )}
        onClick={() => hasDiff && setExpanded((v) => !v)}
        aria-expanded={expanded}
      >
        <div className="flex items-start gap-3">
          <Chip tone={CHANGE_TYPE_TONES[change.change_type]}>
            {change.change_type.replace("_", " ")}
          </Chip>

          <div className="flex-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium text-[var(--text-primary)]">
                {change.description || "No description"}
              </span>
              <span className={`text-xs font-medium ${STATUS_COLORS[change.status]}`}>
                {change.status}
              </span>
            </div>
            <div className="mt-0.5 text-xs text-[var(--text-tertiary)]">
              {triggeredByLabel} ·{" "}
              {new Date(change.created_at).toLocaleString()}
              {change.project_id ? <> · project {change.project_id}</> : <> · platform scope</>}
              {change.agent_id && <> · {change.agent_id}</>}
              {change.applied_at && (
                <> · applied {new Date(change.applied_at).toLocaleString()}</>
              )}
            </div>
          </div>

          {hasDiff && (
            <span className="mt-1 shrink-0 text-xs text-[var(--text-tertiary)]">
              {expanded ? "▲ hide diff" : "▼ show diff"}
            </span>
          )}
        </div>
      </button>

      {queenRunHref && (
        <div className="border-t border-[var(--border-subtle)] px-4 py-2">
          <ActionLink href={queenRunHref} variant="inline" className="text-xs font-medium">
            Open Queen run detail
          </ActionLink>
        </div>
      )}

      {expanded && hasDiff && (
        <div className="overflow-x-auto border-t border-[var(--border-subtle)] bg-[var(--text-primary)]">
          <pre className="whitespace-pre p-4 text-xs leading-5 text-slate-100">
            {renderDiff(change.diff_content!)}
          </pre>
        </div>
      )}
    </div>
  );
}

function renderDiff(raw: string): React.ReactNode {
  return raw.split("\n").map((line, i) => {
    let color = "text-slate-300";
    if (line.startsWith("+")) color = "text-emerald-300";
    else if (line.startsWith("-")) color = "text-rose-300";
    else if (line.startsWith("@@")) color = "text-sky-300";

    return (
      <span key={i} className={`block font-mono ${color}`}>
        {line || " "}
      </span>
    );
  });
}
