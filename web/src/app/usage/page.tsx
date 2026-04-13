"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { TrendChart } from "@/components/trend-chart";
import { Button } from "@/components/ui/button";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { DashboardErrorBoundary } from "@/components/ui/error-boundary";
import { MetricCard } from "@/components/ui/metric-card";
import { PageHeader } from "@/components/ui/page-header";
import { PageLoader } from "@/components/ui/page-loader";
import { Surface } from "@/components/ui/surface";
import { Tabs, type TabOption } from "@/components/ui/tabs";
import { projectsApi } from "@/lib/api";
import type { MetricsDataPoint, TokenUsageDayRow, TokenUsageScopeRow } from "@/types/api";

const DAY_OPTIONS = [7, 14, 30] as const;
const DAY_TABS: readonly TabOption<(typeof DAY_OPTIONS)[number]>[] = DAY_OPTIONS.map((day) => ({
  value: day,
  label: `${day}d`,
}));

export default function UsageOverviewPage() {
  const [days, setDays] = useState<(typeof DAY_OPTIONS)[number]>(30);

  const { data: dailyUsage, isPending, error: dailyUsageError } = useQuery({
    queryKey: ["account-token-usage", days],
    queryFn: () => projectsApi.getAccountTokenUsage(days),
  });

  const { data: projectUsage, error: projectUsageError } = useQuery({
    queryKey: ["account-project-token-usage", days],
    queryFn: () => projectsApi.getAccountProjectTokenUsage(days),
  });

  const dailyColumns = useMemo<DataTableColumn<TokenUsageDayRow>[]>(
    () => [
      {
        key: "date",
        header: "Day",
        width: "w-[22%] min-w-[9rem]",
        renderCell: (row) => <DataCellText primary={row.date} />,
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
        renderCell: (row) => (
          <DataCellText primary={formatNumber(row.input_tokens + row.output_tokens)} align="right" />
        ),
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

  const projectColumns = useMemo<DataTableColumn<TokenUsageScopeRow>[]>(
    () => [
      {
        key: "project",
        header: "Project ID",
        width: "w-[34%] min-w-[10.5rem]",
        renderCell: (row) => (
          <DataCellText
            primary={row.scope_id}
            primaryMono
            primaryTruncate
          />
        ),
      },
      {
        key: "model",
        header: "Model",
        width: "w-[18%] min-w-[7rem]",
        renderCell: (row) => <DataCellText primary={row.model} primaryTruncate />,
      },
      {
        key: "requests",
        header: "Requests",
        width: "w-[14%] min-w-[5.75rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatNumber(row.request_count)} align="right" />,
      },
      {
        key: "cost",
        header: "Cost",
        width: "w-[14%] min-w-[5.75rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatCost(row.estimated_cost_usd)} align="right" />,
      },
      {
        key: "total",
        header: "Total",
        width: "w-[20%] min-w-[6.75rem]",
        align: "right",
        renderCell: (row) => (
          <DataCellText primary={formatNumber(row.input_tokens + row.output_tokens)} align="right" />
        ),
      },
    ],
    [],
  );

  if (isPending) {
    return (
      <PageLoader
        title="Loading usage overview"
        description="Preparing account-level token totals, charts, and project rollups."
      />
    );
  }

  if (dailyUsageError || projectUsageError) {
    return (
      <EmptyState
        title="Failed to load usage"
        description="Usage metrics could not be loaded for the selected time window."
        tone="danger"
      />
    );
  }

  const totalInput = (dailyUsage ?? []).reduce((sum, row) => sum + row.input_tokens, 0);
  const totalOutput = (dailyUsage ?? []).reduce((sum, row) => sum + row.output_tokens, 0);
  const modelCount = new Set((dailyUsage ?? []).map((row) => row.model)).size;
  const projectCount = new Set((projectUsage ?? []).map((row) => row.scope_id)).size;
  const requestCount = (projectUsage ?? []).reduce((sum, row) => sum + row.request_count, 0);
  const chartData = buildUsageTrend(dailyUsage ?? []);
  const canExportCsv = (projectUsage?.length ?? 0) > 0;

  const handleExportCsv = () => {
    if (!projectUsage || projectUsage.length === 0) {
      return;
    }

    const lines = [
      ["project_id", "model", "requests", "input_tokens", "output_tokens", "total_tokens", "estimated_cost_usd"].join(","),
      ...projectUsage.map((row) => [
        escapeCsvValue(row.scope_id),
        escapeCsvValue(row.model),
        String(row.request_count),
        String(row.input_tokens),
        String(row.output_tokens),
        String(row.input_tokens + row.output_tokens),
        row.estimated_cost_usd == null ? "" : String(row.estimated_cost_usd),
      ].join(",")),
    ];
    const csvBlob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const downloadUrl = window.URL.createObjectURL(csvBlob);
    const link = document.createElement("a");
    link.href = downloadUrl;
    link.download = `openhive-usage-${days}d.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(downloadUrl);
  };

  return (
    <div data-testid="usage-page-container" className="space-y-6">
      <PageHeader
        kicker="Usage"
        title="Usage"
        subtitle="Cross-project token usage, model mix, and project-level breakdown across the current account."
        actions={<Tabs value={days} options={DAY_TABS} onChange={setDays} ariaLabel="Usage window" />}
      />

      <DashboardErrorBoundary
        title="Usage surface unavailable"
        description="A usage widget failed while rendering. Try again to recover this page section."
        resetKey={days}
      >
      <Surface tone="tint" padding="compact" className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              Usage overview
            </p>
            <h2 className="mt-1 text-base font-semibold text-[var(--text-primary)]">Account scope</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Daily usage by model, project breakdown, and token totals for the current account.
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={handleExportCsv} disabled={!canExportCsv}>
            Export CSV
          </Button>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          <UsageMiniStat label="Window" value={`${days} days`} />
          <UsageMiniStat label="Projects" value={formatNumber(projectCount)} />
          <UsageMiniStat label="Models" value={formatNumber(modelCount)} />
        </div>
      </Surface>

      <section className="grid gap-3 md:grid-cols-4">
        <MetricCard
          label="Input Tokens"
          value={formatNumber(totalInput)}
          helper={`Last ${days} days`}
        />
        <MetricCard
          label="Output Tokens"
          value={formatNumber(totalOutput)}
          helper={`Last ${days} days`}
          tone="accent"
        />
        <MetricCard
          label="Total Tokens"
          value={formatNumber(totalInput + totalOutput)}
          helper={`${formatNumber(requestCount)} requests`}
        />
        <MetricCard
          label="Projects"
          value={formatNumber(projectCount)}
          helper="Active in window"
        />
      </section>

      <section className="grid gap-4 2xl:grid-cols-[minmax(0,1.04fr)_minmax(0,0.96fr)]">
        <Surface padding="compact" className="min-w-0 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                Trend
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">Daily usage by model</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Combined daily token totals across all visible projects in the selected window.
              </p>
            </div>
            <span className="text-xs font-medium text-[var(--text-tertiary)]">
              {dailyUsage?.length ?? 0} row{(dailyUsage?.length ?? 0) === 1 ? "" : "s"}
            </span>
          </div>

          <TrendChart data={chartData} title="" color="#202320" height={220} />

          {(dailyUsage?.length ?? 0) === 0 ? (
            <EmptyState
              title="No usage data for this window"
              description="No model activity was recorded for the selected account window."
            />
          ) : (
            <>
              <div className="md:hidden">
                <UsageDailyMobileList rows={dailyUsage ?? []} />
              </div>
              <div className="hidden md:block">
                <DataTable
                  ariaLabel="Daily usage by model"
                  columns={dailyColumns}
                  rows={dailyUsage ?? []}
                  getRowKey={(row) => getUsageRowKey(row)}
                  density="compact"
                />
              </div>
            </>
          )}
        </Surface>

        <Surface padding="compact" className="min-w-0 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                Usage
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">Project Breakdown</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Per-project rollups for the same time window.
              </p>
            </div>
            <span className="text-xs font-medium text-[var(--text-tertiary)]">
              {projectUsage?.length ?? 0} project{(projectUsage?.length ?? 0) === 1 ? "" : "s"}
            </span>
          </div>

          {(projectUsage?.length ?? 0) === 0 ? (
            <EmptyState
              title="No cross-project usage data"
              description="Project rollups will appear here when usage is recorded in the selected window."
            />
          ) : (
            <>
              <div className="md:hidden">
                <UsageProjectMobileList rows={projectUsage ?? []} />
              </div>
              <div className="hidden md:block">
                <DataTable
                  ariaLabel="Project usage breakdown"
                  columns={projectColumns}
                  rows={projectUsage ?? []}
                  getRowKey={(row) => getUsageRowKey(row)}
                  density="compact"
                />
              </div>
            </>
          )}
        </Surface>
      </section>
      </DashboardErrorBoundary>
    </div>
  );
}

function buildUsageTrend(rows: TokenUsageDayRow[]): MetricsDataPoint[] {
  const totals = new Map<string, number>();

  for (const row of rows) {
    totals.set(row.date, (totals.get(row.date) ?? 0) + row.input_tokens + row.output_tokens);
  }

  return [...totals.entries()]
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([date, value]) => ({ date, value }));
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

function escapeCsvValue(value: string) {
  if (value.includes(",") || value.includes("\"") || value.includes("\n")) {
    return `"${value.replaceAll("\"", "\"\"")}"`;
  }
  return value;
}

function UsageMiniStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3">
      <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
        {label}
      </div>
      <div className="mt-1.5 text-sm font-semibold text-[var(--text-primary)]">{value}</div>
    </div>
  );
}

export function UsageDailyMobileList({ rows }: { rows: TokenUsageDayRow[] }) {
  return (
    <div className="space-y-3">
      {rows.map((row) => (
        <article
          key={getUsageRowKey(row)}
          className="rounded-[1.05rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
                Day
              </p>
              <p className="mt-1 text-sm font-semibold text-[var(--text-primary)]">{row.date}</p>
            </div>
            <span className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)]">
              {row.model}
            </span>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-3">
            <UsageMetaCard label="Input" value={formatNumber(row.input_tokens)} />
            <UsageMetaCard label="Output" value={formatNumber(row.output_tokens)} />
            <UsageMetaCard label="Total" value={formatNumber(row.input_tokens + row.output_tokens)} />
          </div>
        </article>
      ))}
    </div>
  );
}

export function UsageProjectMobileList({ rows }: { rows: TokenUsageScopeRow[] }) {
  return (
    <div className="space-y-3">
      {rows.map((row) => (
        <article
          key={getUsageRowKey(row)}
          className="rounded-[1.05rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
        >
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
              Project
            </p>
            <p className="mt-1 break-all font-mono text-xs font-semibold leading-5 text-[var(--text-primary)]">
              {row.scope_id}
            </p>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)]">
              {row.model}
            </span>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-3">
            <UsageMetaCard label="Requests" value={formatNumber(row.request_count)} />
            <UsageMetaCard label="Cost" value={formatCost(row.estimated_cost_usd)} />
            <UsageMetaCard label="Total" value={formatNumber(row.input_tokens + row.output_tokens)} />
          </div>
        </article>
      ))}
    </div>
  );
}

function UsageMetaCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
        {label}
      </p>
      <p className="mt-2 text-sm font-medium text-[var(--text-primary)] [overflow-wrap:anywhere]">{value}</p>
    </div>
  );
}
