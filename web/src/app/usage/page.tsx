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
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardCurrency, formatDashboardNumber } from "@/lib/dashboard-format";
import { UsageDailyMobileList, UsageProjectMobileList } from "./usage-mobile-lists";
import type { MetricsDataPoint, TokenUsageDayRow, TokenUsageScopeRow } from "@/types/api";

const DAY_OPTIONS = [7, 14, 30] as const;
const DAY_TABS: readonly TabOption<(typeof DAY_OPTIONS)[number]>[] = DAY_OPTIONS.map((day) => ({
  value: day,
  label: `${day}d`,
}));

const COPY = {
  en: {
    title: "Usage",
    subtitle: "Cross-project token usage, model mix, and project-level breakdown across the current account.",
    usageWindow: "Usage window",
    loadingTitle: "Loading usage overview",
    loadingDescription: "Preparing account-level token totals, charts, and project rollups.",
    errorTitle: "Failed to load usage",
    errorDescription: "Usage metrics could not be loaded for the selected time window.",
    boundaryTitle: "Usage surface unavailable",
    boundaryDescription: "A usage widget failed while rendering. Try again to recover this page section.",
    overviewEyebrow: "Usage overview",
    overviewTitle: "Account scope",
    overviewDescription: "Daily usage by model, project breakdown, and token totals for the current account.",
    exportCsv: "Export CSV",
    window: "Window",
    projects: "Projects",
    models: "Models",
    inputTokens: "Input Tokens",
    outputTokens: "Output Tokens",
    totalTokens: "Total Tokens",
    lastDays: "Last {days} days",
    requests: "requests",
    activeInWindow: "Active in window",
    trendEyebrow: "Trend",
    trendTitle: "Daily usage by model",
    trendDescription: "Combined daily token totals across all visible projects in the selected window.",
    rows: "rows",
    row: "row",
    noWindowTitle: "No usage data for this window",
    noWindowDescription: "No model activity was recorded for the selected account window.",
    dailyAria: "Daily usage by model",
    breakdownEyebrow: "Usage",
    breakdownTitle: "Project Breakdown",
    breakdownDescription: "Per-project rollups for the same time window.",
    project: "project",
    noBreakdownTitle: "No cross-project usage data",
    noBreakdownDescription: "Project rollups will appear here when usage is recorded in the selected window.",
    breakdownAria: "Project usage breakdown",
    day: "Day",
    input: "Input",
    output: "Output",
    total: "Total",
    model: "Model",
    projectId: "Project ID",
    cost: "Cost",
  },
  "zh-CN": {
    title: "使用情况",
    subtitle: "查看当前账户下跨项目的 Token 使用情况、模型分布和项目级拆分。",
    usageWindow: "使用时间窗口",
    loadingTitle: "正在加载使用概览",
    loadingDescription: "正在准备账户级 Token 汇总、图表和项目拆分。",
    errorTitle: "无法加载使用情况",
    errorDescription: "所选时间窗口的使用指标暂时无法加载。",
    boundaryTitle: "使用视图暂不可用",
    boundaryDescription: "使用情况组件渲染失败，请重试以恢复这一部分页面。",
    overviewEyebrow: "使用概览",
    overviewTitle: "账户范围",
    overviewDescription: "查看当前账户按模型划分的每日使用量、项目拆分和 Token 总量。",
    exportCsv: "导出 CSV",
    window: "窗口",
    projects: "项目",
    models: "模型",
    inputTokens: "输入 Token",
    outputTokens: "输出 Token",
    totalTokens: "Token 总量",
    lastDays: "最近 {days} 天",
    requests: "次请求",
    activeInWindow: "窗口内活跃",
    trendEyebrow: "趋势",
    trendTitle: "按模型查看每日使用量",
    trendDescription: "汇总所选时间窗口内所有可见项目的每日 Token 总量。",
    rows: "行",
    row: "行",
    noWindowTitle: "该时间窗口暂无使用数据",
    noWindowDescription: "所选账户时间窗口内尚未记录任何模型活动。",
    dailyAria: "按模型查看每日使用量",
    breakdownEyebrow: "使用情况",
    breakdownTitle: "项目拆分",
    breakdownDescription: "展示相同时间窗口下的逐项目汇总。",
    project: "个项目",
    noBreakdownTitle: "暂无跨项目使用数据",
    noBreakdownDescription: "当所选时间窗口内记录到使用情况时，这里会显示项目汇总。",
    breakdownAria: "项目使用量拆分",
    day: "日期",
    input: "输入",
    output: "输出",
    total: "总计",
    model: "模型",
    projectId: "项目 ID",
    cost: "成本",
  },
} as const;

export default function UsageOverviewPage() {
  const [days, setDays] = useState<(typeof DAY_OPTIONS)[number]>(30);
  const { language } = useDashboardLanguage();
  const copy = COPY[language];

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
        header: copy.day,
        width: "w-[22%] min-w-[9rem]",
        renderCell: (row) => <DataCellText primary={row.date} />,
      },
      {
        key: "input",
        header: copy.input,
        width: "w-[18%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.input_tokens)} align="right" />,
      },
      {
        key: "output",
        header: copy.output,
        width: "w-[18%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.output_tokens)} align="right" />,
      },
      {
        key: "total",
        header: copy.total,
        width: "w-[18%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => (
          <DataCellText primary={formatDashboardNumber(language, row.input_tokens + row.output_tokens)} align="right" />
        ),
      },
      {
        key: "model",
        header: copy.model,
        width: "w-[24%] min-w-[12rem]",
        renderCell: (row) => <DataCellText primary={row.model} primaryTruncate />,
      },
    ],
    [copy, language],
  );

  const projectColumns = useMemo<DataTableColumn<TokenUsageScopeRow>[]>(
    () => [
      {
        key: "project",
        header: copy.projectId,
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
        header: copy.model,
        width: "w-[18%] min-w-[7rem]",
        renderCell: (row) => <DataCellText primary={row.model} primaryTruncate />,
      },
      {
        key: "requests",
        header: copy.requests,
        width: "w-[14%] min-w-[5.75rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.request_count)} align="right" />,
      },
      {
        key: "cost",
        header: copy.cost,
        width: "w-[14%] min-w-[5.75rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardCurrency(language, row.estimated_cost_usd)} align="right" />,
      },
      {
        key: "total",
        header: copy.total,
        width: "w-[20%] min-w-[6.75rem]",
        align: "right",
        renderCell: (row) => (
          <DataCellText primary={formatDashboardNumber(language, row.input_tokens + row.output_tokens)} align="right" />
        ),
      },
    ],
    [copy, language],
  );

  if (isPending) {
    return (
      <PageLoader
        title={copy.loadingTitle}
        description={copy.loadingDescription}
      />
    );
  }

  if (dailyUsageError || projectUsageError) {
    return (
      <EmptyState
        title={copy.errorTitle}
        description={copy.errorDescription}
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
        kicker={copy.title}
        title={copy.title}
        subtitle={copy.subtitle}
        actions={<Tabs value={days} options={DAY_TABS} onChange={setDays} ariaLabel={copy.usageWindow} />}
      />

      <DashboardErrorBoundary
        title={copy.boundaryTitle}
        description={copy.boundaryDescription}
        resetKey={days}
      >
        <Surface tone="tint" padding="compact" className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {copy.overviewEyebrow}
              </p>
              <h2 className="mt-1 text-base font-semibold text-[var(--text-primary)]">{copy.overviewTitle}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {copy.overviewDescription}
              </p>
            </div>
            <Button variant="secondary" size="sm" onClick={handleExportCsv} disabled={!canExportCsv}>
              {copy.exportCsv}
            </Button>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <UsageMiniStat label={copy.window} value={formatWindowLabel(copy, days)} />
            <UsageMiniStat label={copy.projects} value={formatDashboardNumber(language, projectCount)} />
            <UsageMiniStat label={copy.models} value={formatDashboardNumber(language, modelCount)} />
          </div>
        </Surface>

        <section className="grid gap-3 md:grid-cols-4">
          <MetricCard
            label={copy.inputTokens}
            value={formatDashboardNumber(language, totalInput)}
            helper={copy.lastDays.replace("{days}", String(days))}
          />
          <MetricCard
            label={copy.outputTokens}
            value={formatDashboardNumber(language, totalOutput)}
            helper={copy.lastDays.replace("{days}", String(days))}
            tone="accent"
          />
          <MetricCard
            label={copy.totalTokens}
            value={formatDashboardNumber(language, totalInput + totalOutput)}
            helper={`${formatDashboardNumber(language, requestCount)} ${copy.requests}`}
          />
          <MetricCard
            label={copy.projects}
            value={formatDashboardNumber(language, projectCount)}
            helper={copy.activeInWindow}
          />
        </section>

        <section className="grid gap-4 2xl:grid-cols-[minmax(0,1.04fr)_minmax(0,0.96fr)]">
          <Surface padding="compact" className="min-w-0 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  {copy.trendEyebrow}
                </p>
                <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{copy.trendTitle}</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {copy.trendDescription}
                </p>
              </div>
              <span className="text-xs font-medium text-[var(--text-tertiary)]">
                {formatDashboardNumber(language, dailyUsage?.length ?? 0)} {(dailyUsage?.length ?? 0) === 1 ? copy.row : copy.rows}
              </span>
            </div>

            <TrendChart data={chartData} title="" color="#202320" height={220} language={language} />

            {(dailyUsage?.length ?? 0) === 0 ? (
              <EmptyState
                title={copy.noWindowTitle}
                description={copy.noWindowDescription}
              />
            ) : (
              <>
                <div className="md:hidden">
                  <UsageDailyMobileList rows={dailyUsage ?? []} />
                </div>
                <div className="hidden md:block">
                  <DataTable
                    ariaLabel={copy.dailyAria}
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
                  {copy.breakdownEyebrow}
                </p>
                <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{copy.breakdownTitle}</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {copy.breakdownDescription}
                </p>
              </div>
              <span className="text-xs font-medium text-[var(--text-tertiary)]">
                {formatDashboardNumber(language, projectUsage?.length ?? 0)} {copy.project}
              </span>
            </div>

            {(projectUsage?.length ?? 0) === 0 ? (
              <EmptyState
                title={copy.noBreakdownTitle}
                description={copy.noBreakdownDescription}
              />
            ) : (
              <>
                <div className="md:hidden">
                  <UsageProjectMobileList rows={projectUsage ?? []} />
                </div>
                <div className="hidden md:block">
                  <DataTable
                    ariaLabel={copy.breakdownAria}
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

function formatWindowLabel(copy: (typeof COPY)["en"] | (typeof COPY)["zh-CN"], days: number): string {
  return copy.lastDays.replace("{days}", String(days));
}
