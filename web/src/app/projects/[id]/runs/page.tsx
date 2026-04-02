"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { projectsApi } from "@/lib/api";

export default function ProjectRunsPage() {
  const params = useParams();
  const projectId = params.id as string;
  const [agentId, setAgentId] = useState("");
  const [status, setStatus] = useState("");

  const { data: project, isPending: projectPending } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
  });

  const { data: runs, isPending, error } = useQuery({
    queryKey: ["project-runs", projectId, agentId, status],
    queryFn: () =>
      projectsApi.listRuns(projectId, {
        agentId: agentId || undefined,
        status: status || undefined,
        limit: 100,
      }),
  });

  if (projectPending || isPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-gray-500">Loading runs…</div>
      </div>
    );
  }

  if (error || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-red-600">Failed to load runs.</div>
      </div>
    );
  }

  const agentOptions = project.agents.map((agent) => ({
    id: agent.agent_id,
    label: `${agent.agent_type} · ${agent.agent_id}`,
  }));

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div>
        <Link
          href={`/projects/${projectId}`}
          className="mb-2 inline-block text-sm text-gray-500 hover:text-gray-700"
        >
          ← Project
        </Link>
        <h1 className="text-2xl font-bold text-gray-900">Runs</h1>
        <p className="mt-1 text-sm text-gray-500">
          Runtime executions for {project.project_name}, with prompt, tool, and trace visibility.
        </p>
      </div>

      <section className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm">
        <div className="grid gap-3 md:grid-cols-2">
          <label className="space-y-1">
            <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Agent</span>
            <select
              value={agentId}
              onChange={(event) => setAgentId(event.target.value)}
              className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
            >
              <option value="">All agents</option>
              {agentOptions.map((agent) => (
                <option key={agent.id} value={agent.id}>
                  {agent.label}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1">
            <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Status</span>
            <select
              value={status}
              onChange={(event) => setStatus(event.target.value)}
              className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
            >
              <option value="">All statuses</option>
              <option value="completed">Completed</option>
              <option value="failed">Failed</option>
              <option value="running">Running</option>
            </select>
          </label>
        </div>
      </section>

      {!runs || runs.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-gray-300 bg-white p-12 text-center">
          <div className="text-4xl">🔎</div>
          <p className="mt-3 font-medium text-gray-700">No runs found</p>
          <p className="mt-1 text-sm text-gray-400">
            Agent runs will appear here after Keeper or Scout activity.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {runs.map((run) => (
            <Link
              key={run.run_id}
              href={`/projects/${projectId}/runs/${run.run_id}`}
              className="block rounded-2xl border border-gray-200 bg-white p-4 shadow-sm transition-colors hover:border-gray-300 hover:bg-gray-50"
            >
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <RunStatusBadge status={run.status} />
                    <span className="rounded-full bg-slate-200 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-slate-700">
                      {run.role}
                    </span>
                    <span className="font-medium text-gray-900">{run.agent_id}</span>
                  </div>
                  <div className="text-sm text-gray-600">
                    {run.invocation_source} · {run.sender_name ?? "Unknown sender"}
                  </div>
                  <div className="font-mono text-[11px] text-gray-400">
                    run {run.run_id}
                  </div>
                </div>

                <div className="min-w-52 space-y-2 text-right">
                  <div className="text-sm font-medium text-gray-900">
                    {run.total_input_tokens + run.total_output_tokens} total tokens
                  </div>
                  <div className="text-xs text-gray-500">
                    {run.llm_calls} LLM call{run.llm_calls === 1 ? "" : "s"} · {run.tool_calls} tool call{run.tool_calls === 1 ? "" : "s"}
                  </div>
                  <div className="text-xs text-gray-500">
                    Started {new Date(run.started_at).toLocaleString()}
                  </div>
                  {run.trace_id && (
                    <div className="font-mono text-[11px] text-gray-400">
                      trace {run.trace_id}
                    </div>
                  )}
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function RunStatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    completed: "bg-emerald-100 text-emerald-800",
    failed: "bg-red-100 text-red-700",
    running: "bg-amber-100 text-amber-800",
  };
  return (
    <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${styles[status] ?? "bg-gray-100 text-gray-700"}`}>
      {status}
    </span>
  );
}
