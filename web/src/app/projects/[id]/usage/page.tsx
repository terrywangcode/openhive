"use client";

import type { ReactNode } from "react";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Surface } from "@/components/ui/surface";
import { projectsApi } from "@/lib/api";
import type { TokenUsageDayRow, TokenUsageScopeRow } from "@/types/api";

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

  const dailyColumns = useMemo<DataTableColumn<TokenUsageDayRow>[]>(
    () => [
      {
        key: "date",
        header: "Day",
        width: "w-[22%] min-w-[9rem]",
        renderCell: (row) => <DataCellText primary={row.date} secondary={row.model} />,
      },
      {
        key: "input",
        header: "Input",
        width: "w-[18%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatNumber(row.input_tokens)} align="right" />,
      },
      {
        key: "output",
        header: "Output",
        width: "w-[18%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatNumber(row.output_tokens)} align="right" />,
      },
      {
        key: "total",
        header: "Total",
        width: "w-[18%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatNumber(row.input_tokens + row.output_tokens)} align="right" />,
      },
      {
        key: "model",
        header: "Model",
        width: "w-[24%] min-w-[12rem]",
        renderCell: (row) => <DataCellText primary={row.model} primaryTruncate />,
      },
    ],
    [],
  );

  const scopeColumns = useMemo<DataTableColumn<TokenUsageScopeRow>[]>(
    () => [
      {
        key: "scope",
        header: "Scope",
        width: "w-[28%] min-w-[14rem]",
        renderCell: (row) => <DataCellText primary={row.scope_id} secondary={row.model} primaryMono secondaryTruncate />,
      },
      {
        key: "requests",
        header: "Requests",
        width: "w-[14%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatNumber(row.request_count)} align="right" />,
      },
      {
        key: "input",
        header: "Input",
        width: "w-[14%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatNumber(row.input_tokens)} align="right" />,
      },
      {
        key: "output",
        header: "Output",
        width: "w-[14%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatNumber(row.output_tokens)} align="right" />,
      },
      {
        key: "cost",
        header: "Cost",
        width: "w-[14%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatCost(row.estimated_cost_usd)} align="right" />,
      },
      {
        key: "total",
        header: "Total",
        width: "w-[16%] min-w-[9rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatNumber(row.input_tokens + row.output_tokens)} align="right" />,
      },
    ],
    [],
  );

  if (projectPending || usagePending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">Loading usage...</div>
      </div>
    );
  }

  if (projectError || dailyUsageError || agentUsageError || sessionUsageError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">Failed to load usage.</div>
      </div>
    );
  }

  const totalInput = (dailyUsage ?? []).reduce((sum, row) => sum + row.input_tokens, 0);
  const totalOutput = (dailyUsage ?? []).reduce((sum, row) => sum + row.output_tokens, 0);
  const modelCount = new Set((dailyUsage ?? []).map((row) => row.model)).size;
  const requestCount = (agentUsage ?? []).reduce((sum, row) => sum + row.request_count, 0);

  return (
    <ProjectWorkspaceShell
      project={project}
      title={project.project_name}
      subtitle="Track project token usage by day, agent, and session with one consistent reporting layout."
    >
      <Surface className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-[var(--text-primary)]">Usage window</p>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Review model consumption for the last {days} days across the current project workspace.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 rounded-[1.25rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-1">
            {DAY_OPTIONS.map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => setDays(option)}
                className={days === option
                  ? "rounded-[0.95rem] bg-[var(--text-primary)] px-3 py-2 text-sm font-medium text-white"
                  : "rounded-[0.95rem] px-3 py-2 text-sm font-medium text-[var(--text-secondary)] transition hover:bg-[var(--surface-panel)] hover:text-[var(--text-primary)]"}
              >
                {option}d
              </button>
            ))}
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-4">
          <MetricCard label="Input tokens" value={formatNumber(totalInput)} helper="Prompt and context input" />
          <MetricCard label="Output tokens" value={formatNumber(totalOutput)} helper="Model responses" />
          <MetricCard label="Models" value={String(modelCount)} helper="Distinct models used" />
          <MetricCard label="Requests" value={formatNumber(requestCount)} helper="Across all agents" />
        </div>
      </Surface>

      <UsageSurface
        title="Daily Usage by Model"
        description="Roll up the selected project window by day and model so usage spikes are easy to spot."
        rows={dailyUsage ?? []}
        ariaLabel="Project daily usage"
        columns={dailyColumns}
        emptyTitle="No usage data for this window"
        emptyDescription="This project has not recorded token usage in the selected time window yet."
        trailing={<Chip tone="neutral">{days} day window</Chip>}
      />

      <section className="grid gap-6 xl:grid-cols-2">
        <UsageSurface
          title="Agent Breakdown"
          description="Compare which agents are driving most of the request volume and token spend."
          rows={agentUsage ?? []}
          ariaLabel="Agent usage breakdown"
          columns={scopeColumns}
          emptyTitle="No agent usage yet"
          emptyDescription="Agent-level token usage appears here after the project records LLM traffic."
        />
        <UsageSurface
          title="Session Breakdown"
          description="Inspect usage at the transcript or session level when a specific thread needs review."
          rows={sessionUsage ?? []}
          ariaLabel="Session usage breakdown"
          columns={scopeColumns}
          emptyTitle="No session-linked token usage yet"
          emptyDescription="Session rows appear once Keeper or Scout conversations generate tracked usage."
        />
      </section>
    </ProjectWorkspaceShell>
  );
}

function UsageSurface<Row extends TokenUsageDayRow | TokenUsageScopeRow>({
  title,
  description,
  rows,
  columns,
  ariaLabel,
  emptyTitle,
  emptyDescription,
  trailing,
}: {
  title: string;
  description: string;
  rows: Row[];
  columns: DataTableColumn<Row>[];
  ariaLabel: string;
  emptyTitle: string;
  emptyDescription: string;
  trailing?: ReactNode;
}) {
  return (
    <Surface className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">{description}</p>
        </div>
        {trailing}
      </div>

      {rows.length === 0 ? (
        <EmptyState title={emptyTitle} description={emptyDescription} />
      ) : (
        <DataTable ariaLabel={ariaLabel} columns={columns} rows={rows} getRowKey={getUsageRowKey} />
      )}
    </Surface>
  );
}

function MetricCard({
  label,
  value,
  helper,
}: {
  label: string;
  value: string;
  helper: string;
}) {
  return (
    <Surface tone="muted" padding="compact" className="space-y-2 shadow-none">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</p>
      <div className="text-2xl font-semibold text-[var(--text-primary)]">{value}</div>
      <p className="text-xs text-[var(--text-secondary)]">{helper}</p>
    </Surface>
  );
}

function getUsageRowKey(row: TokenUsageDayRow | TokenUsageScopeRow) {
  if ("date" in row) {
    return `${row.date}-${row.model}`;
  }
  return `${row.scope_id}-${row.model}`;
}

function formatNumber(value: number) {
  return new Intl.NumberFormat("en-US").format(value);
}

function formatCost(value: number | null | undefined) {
  if (value == null) {
    return "-";
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(value);
}
