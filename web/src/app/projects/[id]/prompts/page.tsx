"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { PromptReviewPanel } from "@/components/prompt-review-panel";
import { projectsApi } from "@/lib/api";

export default function PromptTestsPage() {
  const params = useParams();
  const projectId = params.id as string;
  const queryClient = useQueryClient();
  const [manualSelectedTestId, setManualSelectedTestId] = useState<string | null>(null);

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

  const preferredSelection = useMemo(
    () => tests?.find((test) => test.status === "pending")?.test_id ?? tests?.[0]?.test_id ?? null,
    [tests],
  );
  const selectedTestId =
    tests?.some((test) => test.test_id === manualSelectedTestId)
      ? manualSelectedTestId
      : preferredSelection;

  if (isPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-gray-500">Loading prompt tests...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-red-600">Failed to load prompt tests.</div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div>
        <Link
          href={`/projects/${projectId}`}
          className="mb-3 inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1.5 text-sm text-slate-600 transition hover:bg-slate-200 hover:text-slate-900"
        >
          <span aria-hidden="true">←</span>
          <span>Project</span>
        </Link>
        <div className="max-w-3xl">
          <h1 className="text-3xl font-semibold tracking-tight text-slate-900">Prompt review workspace</h1>
          <p className="mt-2 text-sm leading-6 text-slate-500">
            Compare production and candidate prompts, inspect sample-by-sample output deltas, and
            record a clear approval decision from one place.
          </p>
        </div>
      </div>

      {!tests || tests.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-slate-300 bg-white px-8 py-16 text-center shadow-sm">
          <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
            Prompt Testing
          </div>
          <div className="mt-4 text-4xl">Review queue is empty</div>
          <p className="mx-auto mt-4 max-w-2xl text-sm leading-6 text-slate-500">
            Add a <code className="rounded bg-slate-100 px-1.5 py-0.5">shadow_prompt</code> entry
            to a pipeline step. The next run will create a side-by-side review item here so PMs can
            approve or reject with evidence.
          </p>
        </div>
      ) : (
        <PromptReviewPanel
          tests={tests}
          selectedTestId={selectedTestId}
          onSelectTest={setManualSelectedTestId}
          onApprove={(testId) => approveMutation.mutate(testId)}
          onReject={(testId) => rejectMutation.mutate(testId)}
          busy={approveMutation.isPending || rejectMutation.isPending}
        />
      )}
    </div>
  );
}
