"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import Link from "next/link";
import { projectsApi } from "@/lib/api";
import type { PromptTestRecord } from "@/types/api";

export default function PromptTestsPage() {
  const params = useParams();
  const projectId = params.id as string;
  const queryClient = useQueryClient();
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const { data: tests, isPending, error } = useQuery({
    queryKey: ["prompt-tests", projectId],
    queryFn: () => projectsApi.listPromptTests(projectId),
  });

  const approveMutation = useMutation({
    mutationFn: (testId: string) => projectsApi.approvePromptTest(projectId, testId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["prompt-tests", projectId] }),
  });

  const rejectMutation = useMutation({
    mutationFn: (testId: string) => projectsApi.rejectPromptTest(projectId, testId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["prompt-tests", projectId] }),
  });

  if (isPending) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-gray-500">Loading prompt tests…</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-red-600">Failed to load prompt tests.</div>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <div>
        <Link
          href={`/projects/${projectId}`}
          className="text-sm text-gray-500 hover:text-gray-700 mb-2 inline-block"
        >
          ← Project
        </Link>
        <h1 className="text-2xl font-bold text-gray-900">Prompt Comparison</h1>
        <p className="text-sm text-gray-500 mt-1">
          Shadow prompt test results — compare production vs candidate prompts before switching.
        </p>
      </div>

      {!tests || tests.length === 0 ? (
        <div className="bg-white border rounded-lg p-12 text-center">
          <div className="text-4xl mb-4">🔬</div>
          <p className="text-gray-600 font-medium mb-2">No shadow tests yet</p>
          <p className="text-gray-400 text-sm max-w-md mx-auto">
            Add a <code className="bg-gray-100 px-1 rounded">shadow_prompt</code> key to a step in{" "}
            <code className="bg-gray-100 px-1 rounded">pipeline.yaml</code>. The next pipeline run
            will automatically compare both prompts and show results here.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {tests.map((test) => (
            <PromptTestRow
              key={test.test_id}
              test={test}
              expanded={expandedId === test.test_id}
              onToggle={() => setExpandedId(expandedId === test.test_id ? null : test.test_id)}
              onApprove={() => approveMutation.mutate(test.test_id)}
              onReject={() => rejectMutation.mutate(test.test_id)}
              busy={approveMutation.isPending || rejectMutation.isPending}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function PromptTestRow({
  test,
  expanded,
  onToggle,
  onApprove,
  onReject,
  busy,
}: {
  test: PromptTestRecord;
  expanded: boolean;
  onToggle: () => void;
  onApprove: () => void;
  onReject: () => void;
  busy: boolean;
}) {
  const statusColors = {
    pending: "bg-yellow-100 text-yellow-800",
    approved: "bg-green-100 text-green-800",
    rejected: "bg-red-100 text-red-800",
  } as const;

  const diffPercent =
    test.total_count > 0 ? Math.round((test.diff_count / test.total_count) * 100) : 0;
  const productionOutput = test.production_output ?? [];
  const shadowOutput = test.shadow_output ?? [];

  return (
    <div className="bg-white border rounded-lg overflow-hidden">
      {/* Row header */}
      <div
        className="px-4 py-3 flex items-center gap-4 cursor-pointer hover:bg-gray-50 transition-colors"
        onClick={onToggle}
      >
        <span
          className={`shrink-0 px-2 py-0.5 rounded-full text-xs font-medium ${statusColors[test.status]}`}
        >
          {test.status}
        </span>

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 text-sm text-gray-700">
            <span className="font-medium truncate">{test.forager_id}</span>
            <span className="text-gray-400">·</span>
            <span>{new Date(test.run_at).toLocaleString()}</span>
          </div>
        </div>

        <div className="shrink-0 text-sm text-gray-600">
          <span className={diffPercent > 20 ? "text-orange-600 font-medium" : ""}>
            {test.diff_count}/{test.total_count} diffs ({diffPercent}%)
          </span>
        </div>

        <span className="text-gray-400 text-xs">{expanded ? "▲" : "▼"}</span>
      </div>

      {/* Expanded: side-by-side prompt + sample comparison */}
      {expanded && (
        <div className="border-t px-4 py-4 space-y-4">
          {/* Prompt comparison */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <div className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">
                Production Prompt
              </div>
              <pre className="text-xs bg-gray-50 border rounded p-3 whitespace-pre-wrap overflow-auto max-h-48">
                {test.production_prompt ?? "(not recorded)"}
              </pre>
            </div>
            <div>
              <div className="text-xs font-medium text-blue-600 uppercase tracking-wide mb-1">
                Shadow Prompt (candidate)
              </div>
              <pre className="text-xs bg-blue-50 border border-blue-200 rounded p-3 whitespace-pre-wrap overflow-auto max-h-48">
                {test.shadow_prompt}
              </pre>
            </div>
          </div>

          {/* Sample output comparison */}
          {productionOutput.length > 0 && (
            <div>
              <div className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
                Sample Outputs (first {productionOutput.length})
              </div>
              <div className="grid grid-cols-2 gap-4 text-xs">
                <div>
                  <div className="font-medium text-gray-600 mb-1">Production</div>
                  <pre className="bg-gray-50 border rounded p-2 overflow-auto max-h-32 whitespace-pre-wrap">
                    {JSON.stringify(productionOutput, null, 2)}
                  </pre>
                </div>
                <div>
                  <div className="font-medium text-blue-600 mb-1">Shadow</div>
                  <pre className="bg-blue-50 border border-blue-200 rounded p-2 overflow-auto max-h-32 whitespace-pre-wrap">
                    {JSON.stringify(shadowOutput, null, 2)}
                  </pre>
                </div>
              </div>
            </div>
          )}

          {/* Action buttons */}
          {test.status === "pending" && (
            <div className="flex gap-3 pt-2">
              <button
                onClick={onApprove}
                disabled={busy}
                className="px-4 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium rounded-md transition-colors"
              >
                ✓ Approve — switch to shadow prompt
              </button>
              <button
                onClick={onReject}
                disabled={busy}
                className="px-4 py-2 bg-red-100 hover:bg-red-200 disabled:opacity-50 text-red-700 text-sm font-medium rounded-md transition-colors"
              >
                ✗ Reject
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
