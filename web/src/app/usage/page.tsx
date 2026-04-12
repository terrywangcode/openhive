"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { TrendChart } from "@/components/trend-chart";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { MetricCard } from "@/components/ui/metric-card";
import { PageHeader } from "@/components/ui/page-header";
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
  const [days, setDays] = useState<(typeof DAY_OPTIONS)[number]>(7);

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
        header: "Project",
        width: "w-[28%] min-w-[14rem]",
        renderCell: (row) => (
          <DataCellText
            primary={row.scope_id}
            secondary={row.model}
            primaryMono
            primaryTruncate
            secondaryTruncate
          />
        ),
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
        renderCell: (row) => (
          <DataCellText primary={formatNumber(row.input_tokens + row.output_tokens)} align="right" />
        ),
      },
    ],
    [],
  );

  if (isPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">Loading usage...</div>
      </div>
    );
  }

  if (dailyUsageError || projectUsageError) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">Failed to load usage.</div>
      </div>
    );
  }

  const totalInput = (dailyUsage ?? []).reduce((sum, row) => sum + row.input_tokens, 0);
  const totalOutput = (dailyUsage ?? []).reduce((sum, row) => sum + row.output_tokens, 0);
  const modelCount = new Set((dailyUsage ?? []).map((row) => row.model)).size;
  const projectCount = new Set((projectUsage ?? []).map((row) => row.scope_id)).size;
  const requestCount = (projectUsage ?? []).reduce((sum, row) => sum + row.request_count, 0);
  const chartData = buildUsageTrend(dailyUsage ?? []);

  return (
    <div data-testid="usage-page-container" className="space-y-6">
      <PageHeader
        kicker="Operations"
        title="Usage Overview"
        subtitle="Cross-project token usage for projects you can access."
        actions={<Tabs value={days} options={DAY_TABS} onChange={setDays} ariaLabel="Usage window" />}
      />

      <Surface tone="tint" padding="compact" className="flex flex-wrap items-center gap-3 sm:gap-4">
        <Chip tone="accent">Window: {days} days</Chip>
        <Chip tone="neutral">Models observed: {modelCount}</Chip>
        <Chip tone="neutral">Projects tracked: {projectCount}</Chip>
        <Chip tone="neutral">Requests: {formatNumber(requestCount)}</Chip>
      </Surface>

      <section className="grid gap-4 md:grid-cols-4">
        <MetricCard
          label="Input Tokens"
          value={formatNumber(totalInput)}
          helper="Inbound model tokens across the selected window."
        />
        <MetricCard
          label="Output Tokens"
          value={formatNumber(totalOutput)}
          helper="Assistant tokens returned across the same period."
          tone="accent"
        />
        <MetricCard
          label="Total Tokens"
          value={formatNumber(totalInput + totalOutput)}
          helper="Combined token footprint for the current account view."
        />
        <MetricCard
          label="Projects"
          value={formatNumber(projectCount)}
          helper="Projects contributing usage in this window."
        />
      </section>

      <Surface className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">Daily token trend</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Combined daily token totals across all visible projects in the selected window.
            </p>
          </div>
          <Chip tone="neutral">{chartData.length} day{chartData.length === 1 ? "" : "s"}</Chip>
        </div>
        <TrendChart data={chartData} title="" color="#0f766e" height={320} />
      </Surface>

      <section className="grid gap-6 xl:grid-cols-[1.1fr_1fr]">
        <UsageDataSurface
          title="Daily Usage by Model"
          subtitle="Each row aggregates one model on one calendar day."
          rows={dailyUsage ?? []}
          columns={dailyColumns}
          ariaLabel="Daily usage by model"
          emptyTitle="No usage data for this window"
          emptyDescription="No model activity was recorded for the selected account window."
        />

        <UsageDataSurface
          title="Project Breakdown"
          subtitle="Per-project rollups for the same time window."
          rows={projectUsage ?? []}
          columns={projectColumns}
          ariaLabel="Project usage breakdown"
          emptyTitle="No cross-project usage data"
          emptyDescription="Project rollups will appear here when usage is recorded in the selected window."
        />
      </section>
    </div>
  );
}

function UsageDataSurface<Row extends TokenUsageDayRow | TokenUsageScopeRow>({
  title,
  subtitle,
  rows,
  columns,
  ariaLabel,
  emptyTitle,
  emptyDescription,
}: {
  title: string;
  subtitle: string;
  rows: Row[];
  columns: DataTableColumn<Row>[];
  ariaLabel: string;
  emptyTitle: string;
  emptyDescription: string;
}) {
  return (
    <Surface className="space-y-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">{subtitle}</p>
        </div>
        <Chip tone="neutral">{rows.length} row{rows.length === 1 ? "" : "s"}</Chip>
      </div>

      {rows.length === 0 ? (
        <EmptyState title={emptyTitle} description={emptyDescription} />
      ) : (
        <DataTable
          ariaLabel={ariaLabel}
          columns={columns}
          rows={rows}
          getRowKey={(row) => getUsageRowKey(row)}
        />
      )}
    </Surface>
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
