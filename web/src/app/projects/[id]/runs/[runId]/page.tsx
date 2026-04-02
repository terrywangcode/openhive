"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { RunDetailPanel } from "@/components/run-detail";
import { projectsApi } from "@/lib/api";

export default function ProjectRunDetailPage() {
  const params = useParams();
  const projectId = params.id as string;
  const runId = params.runId as string;

  const { data: run, isPending, error } = useQuery({
    queryKey: ["project-run", projectId, runId],
    queryFn: () => projectsApi.getRun(projectId, runId),
  });

  if (isPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-gray-500">Loading run…</div>
      </div>
    );
  }

  if (error || !run) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-red-600">Failed to load run.</div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div>
        <Link
          href={`/projects/${projectId}/runs`}
          className="mb-2 inline-block text-sm text-gray-500 hover:text-gray-700"
        >
          ← Runs
        </Link>
        <h1 className="text-2xl font-bold text-gray-900">Run Detail</h1>
        <p className="mt-1 text-sm text-gray-500">
          {run.agent_id} · {run.started_at ? new Date(run.started_at).toLocaleString() : run.run_id}
        </p>
      </div>

      <RunDetailPanel
        run={run}
        selectedRunId={run.run_id}
        onSelectRun={() => {}}
        runIds={[run.run_id]}
      />
    </div>
  );
}
