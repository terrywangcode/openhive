"use client";

import Link from "next/link";
import { useState } from "react";
import type { ChangeRecord } from "@/types/api";

const CHANGE_TYPE_COLORS: Record<ChangeRecord["change_type"], string> = {
  config_update: "bg-blue-100 text-blue-700",
  prompt_update: "bg-cyan-100 text-cyan-700",
  skill_update: "bg-indigo-100 text-indigo-700",
  skill_install: "bg-purple-100 text-purple-700",
  forager_deploy: "bg-orange-100 text-orange-700",
  manual: "bg-gray-100 text-gray-700",
};

const STATUS_COLORS: Record<ChangeRecord["status"], string> = {
  pending: "text-yellow-600",
  approved: "text-green-600",
  rejected: "text-red-500",
  applied: "text-gray-500",
  failed: "text-rose-600",
  suppressed: "text-amber-600",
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
    <div className="border rounded-lg overflow-hidden bg-white">
      <button
        className="w-full text-left px-4 py-3 hover:bg-gray-50 transition-colors"
        onClick={() => hasDiff && setExpanded((v) => !v)}
        aria-expanded={expanded}
      >
        <div className="flex items-start gap-3">
          <span
            className={`shrink-0 mt-0.5 px-2 py-0.5 rounded text-xs font-medium ${CHANGE_TYPE_COLORS[change.change_type]}`}
          >
            {change.change_type.replace("_", " ")}
          </span>

          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-sm font-medium text-gray-900">
                {change.description || "No description"}
              </span>
              <span className={`text-xs font-medium ${STATUS_COLORS[change.status]}`}>
                {change.status}
              </span>
            </div>
            <div className="text-xs text-gray-400 mt-0.5">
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
            <span className="shrink-0 text-xs text-gray-400 mt-1">
              {expanded ? "▲ hide diff" : "▼ show diff"}
            </span>
          )}
        </div>
      </button>

      {queenRunHref && (
        <div className="border-t border-gray-100 px-4 py-2">
          <Link
            href={queenRunHref}
            className="text-xs font-medium text-blue-600 hover:text-blue-800 hover:underline"
          >
            Open Queen run detail
          </Link>
        </div>
      )}

      {expanded && hasDiff && (
        <div className="border-t bg-gray-900 overflow-x-auto">
          <pre className="p-4 text-xs font-mono leading-5 text-gray-100 whitespace-pre">
            {renderDiff(change.diff_content!)}
          </pre>
        </div>
      )}
    </div>
  );
}

function renderDiff(raw: string): React.ReactNode {
  return raw.split("\n").map((line, i) => {
    let color = "text-gray-300";
    if (line.startsWith("+")) color = "text-green-400";
    else if (line.startsWith("-")) color = "text-red-400";
    else if (line.startsWith("@@")) color = "text-blue-300";

    return (
      <span key={i} className={`block ${color}`}>
        {line || " "}
      </span>
    );
  });
}
