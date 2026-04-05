"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { projectsApi } from "@/lib/api";

const DAY_OPTIONS = [7, 14, 30] as const;

export default function ProjectUsagePage() {
  const params = useParams();
  const projectId = params.id as string;
  const [days, setDays] = useState<number>(7);

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
  });

  const { data: dailyUsage, isPending: usagePending, error: dailyUsageError } = useQuery({
    queryKey: ["token-usage", projectId, days],
    queryFn: () => projectsApi.getTokenUsage(projectId, days),
  });

  const { data: agentUsage, error: agentUsageError } = useQuery({
    queryKey: ["token-usage-agents", projectId, days],
    queryFn: () => projectsApi.getAgentTokenUsage(projectId, days),
  });

  const { data: sessionUsage, error: sessionUsageError } = useQuery({
    queryKey: ["token-usage-sessions", projectId, days],
    queryFn: () => projectsApi.getSessionTokenUsage(projectId, days),
  });

  if (projectPending || usagePending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-gray-500">Loading usage…</div>
      </div>
    );
  }

  if (projectError || dailyUsageError || agentUsageError || sessionUsageError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-red-600">Failed to load usage.</div>
      </div>
    );
  }

  const totalInput = (dailyUsage ?? []).reduce((sum, row) => sum + row.input_tokens, 0);
  const totalOutput = (dailyUsage ?? []).reduce((sum, row) => sum + row.output_tokens, 0);

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div>
        <Link
          href={`/projects/${projectId}`}
          className="mb-2 inline-block text-sm text-gray-500 hover:text-gray-700"
        >
          ← Project
        </Link>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Usage</h1>
            <p className="mt-1 text-sm text-gray-500">
              Token usage by model, agent, and session for {project.project_name}.
            </p>
          </div>

          <div className="flex items-center gap-2 rounded-2xl border border-gray-200 bg-white p-1 shadow-sm">
            {DAY_OPTIONS.map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => setDays(option)}
                className={`rounded-xl px-3 py-1.5 text-sm transition-colors ${
                  days === option
                    ? "bg-gray-900 text-white"
                    : "text-gray-600 hover:bg-gray-100"
                }`}
              >
                {option}d
              </button>
            ))}
          </div>
        </div>
      </div>

      <section className="grid gap-4 md:grid-cols-3">
        <MetricCard label="Input Tokens" value={formatNumber(totalInput)} />
        <MetricCard label="Output Tokens" value={formatNumber(totalOutput)} />
        <MetricCard label="Total Tokens" value={formatNumber(totalInput + totalOutput)} />
      </section>

      <section className="grid gap-6 xl:grid-cols-[1.2fr_1fr]">
        <UsageTable
          title="Daily Usage by Model"
          columns={["Date", "Model", "Input", "Output"]}
          rows={(dailyUsage ?? []).map((row) => [
            row.date,
            row.model,
            formatNumber(row.input_tokens),
            formatNumber(row.output_tokens),
          ])}
        />

        <UsageTable
          title="Agent Breakdown"
          columns={["Agent", "Model", "Requests", "Cost", "Total"]}
          rows={(agentUsage ?? []).map((row) => [
            row.scope_id,
            row.model,
            formatNumber(row.request_count),
            formatCost(row.estimated_cost_usd),
            formatNumber(row.input_tokens + row.output_tokens),
          ])}
        />
      </section>

      <UsageTable
        title="Session Breakdown"
        columns={["Session", "Model", "Requests", "Cost", "Input", "Output"]}
        rows={(sessionUsage ?? []).map((row) => [
          row.scope_id,
          row.model,
          formatNumber(row.request_count),
          formatCost(row.estimated_cost_usd),
          formatNumber(row.input_tokens),
          formatNumber(row.output_tokens),
        ])}
        emptyText="No session-linked token usage yet."
      />
    </div>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <div className="text-xs font-medium uppercase tracking-wide text-gray-500">{label}</div>
      <div className="mt-3 text-3xl font-semibold text-gray-900">{value}</div>
    </div>
  );
}

function UsageTable({
  title,
  columns,
  rows,
  emptyText = "No usage data for this window.",
}: {
  title: string;
  columns: string[];
  rows: string[][];
  emptyText?: string;
}) {
  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-gray-900">{title}</h2>
      {rows.length === 0 ? (
        <div className="mt-6 text-sm text-gray-400">{emptyText}</div>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-gray-200 text-xs uppercase tracking-wide text-gray-500">
              <tr>
                {columns.map((column) => (
                  <th key={column} className="px-3 py-2 font-medium">
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={`${title}-${index}`} className="border-b border-gray-100 last:border-b-0">
                  {row.map((cell, cellIndex) => (
                    <td
                      key={`${title}-${index}-${cellIndex}`}
                      className={`px-3 py-3 text-gray-700 ${cellIndex === 0 ? "font-mono text-xs" : ""}`}
                    >
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function formatNumber(value: number) {
  return new Intl.NumberFormat("en-US").format(value);
}

function formatCost(value: number | null | undefined) {
  if (value == null) {
    return "—";
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(value);
}
