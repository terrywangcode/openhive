"use client";

import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { RunDetailPanel } from "@/components/run-detail";
import { ActionLink } from "@/components/ui/action-link";
import { PageHeader } from "@/components/ui/page-header";
import { Surface } from "@/components/ui/surface";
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
        <div className="text-[var(--text-secondary)]">Loading run...</div>
      </div>
    );
  }

  if (error || !run) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">Failed to load run.</div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <ActionLink href={`/projects/${projectId}/runs`} variant="subtle">
        Back to Runs
      </ActionLink>

      <PageHeader
        kicker="Project Workspace"
        title="Run Detail"
        subtitle={`${run.agent_id} · ${run.started_at ? new Date(run.started_at).toLocaleString() : run.run_id}`}
      />

      <Surface tone="tint" padding="compact" className="shadow-none">
        <p className="text-sm text-[var(--text-secondary)]">
          Inspect one run in depth without leaving the shared dashboard shell. The detail panel below
          reuses the same operational grammar as the rest of the project workspace.
        </p>
      </Surface>

      <RunDetailPanel
        run={run}
        selectedRunId={run.run_id}
        onSelectRun={() => {}}
        runIds={[run.run_id]}
      />
    </div>
  );
}
