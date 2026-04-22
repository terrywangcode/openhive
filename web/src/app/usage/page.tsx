"use client";

import { useEffect, useMemo, useState } from "react";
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
import { TablePagination } from "@/components/ui/table-pagination";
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
const USAGE_TABLE_PAGE_SIZE = 10;

export default function UsageOverviewPage() {
  const [days, setDays] = useState<(typeof DAY_OPTIONS)[number]>(30);
  const [dailyPage, setDailyPage] = useState(1);
  const [projectPage, setProjectPage] = useState(1);
  const [mobileTrendExpanded, setMobileTrendExpanded] = useState(false);
  const [isRetrying, setIsRetrying] = useState(false);
  const { language, t } = useDashboardLanguage();

  const { data: dailyUsage, isPending, error: dailyUsageError, refetch: refetchDailyUsage } = useQuery({
    queryKey: ["account-token-usage", days],
    queryFn: () => projectsApi.getAccountTokenUsage(days),
  });

  const { data: projectUsage, error: projectUsageError, refetch: refetchProjectUsage } = useQuery({
    queryKey: ["account-project-token-usage", days],
    queryFn: () => projectsApi.getAccountProjectTokenUsage(days),
  });

  const dailyColumns = useMemo<DataTableColumn<TokenUsageDayRow>[]>(
    () => [
      {
        key: "date",
        header: t("usage.shared.day"),
        width: "w-[22%] min-w-[9rem]",
        renderCell: (row) => <DataCellText primary={row.date} />,
      },
      {
        key: "input",
        header: t("usage.shared.input"),
        width: "w-[18%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.input_tokens)} align="right" />,
      },
      {
        key: "output",
        header: t("usage.shared.output"),
        width: "w-[18%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.output_tokens)} align="right" />,
      },
      {
        key: "total",
        header: t("usage.shared.total"),
        width: "w-[18%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => (
          <DataCellText primary={formatDashboardNumber(language, row.input_tokens + row.output_tokens)} align="right" />
        ),
      },
      {
        key: "model",
        header: t("usage.shared.model"),
        width: "w-[24%] min-w-[12rem]",
        renderCell: (row) => <DataCellText primary={row.model} />,
      },
    ],
    [language, t],
  );

  const projectColumns = useMemo<DataTableColumn<TokenUsageScopeRow>[]>(
    () => [
      {
        key: "project",
        header: t("usage.shared.projectId"),
        width: "w-[34%] min-w-[10.5rem]",
        renderCell: (row) => (
          <DataCellText
            primary={row.scope_id}
            primaryMono
          />
        ),
      },
      {
        key: "model",
        header: t("usage.shared.model"),
        width: "w-[18%] min-w-[7rem]",
        renderCell: (row) => <DataCellText primary={row.model} />,
      },
      {
        key: "requests",
        header: t("usage.shared.requests"),
        width: "w-[14%] min-w-[5.75rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.request_count)} align="right" />,
      },
      {
        key: "cost",
        header: t("usage.shared.cost"),
        width: "w-[14%] min-w-[5.75rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardCurrency(language, row.estimated_cost_usd)} align="right" />,
      },
      {
        key: "total",
        header: t("usage.shared.total"),
        width: "w-[20%] min-w-[6.75rem]",
        align: "right",
        renderCell: (row) => (
          <DataCellText primary={formatDashboardNumber(language, row.input_tokens + row.output_tokens)} align="right" />
        ),
      },
    ],
    [language, t],
  );

  useEffect(() => {
    setDailyPage(1);
    setProjectPage(1);
    setMobileTrendExpanded(false);
  }, [days]);

  if (isPending) {
    return (
      <PageLoader
        title={t("usage.account.loadingTitle")}
        description={t("usage.account.loadingDescription")}
      />
    );
  }

  if (dailyUsageError || projectUsageError) {
    const handleRetry = async () => {
      setIsRetrying(true);
      try {
        await Promise.all([refetchDailyUsage(), refetchProjectUsage()]);
      } finally {
        setIsRetrying(false);
      }
    };

    return (
      <EmptyState
        title={t("usage.account.errorTitle")}
        description={t("usage.account.errorDescription")}
        tone="danger"
        actions={(
          <Button variant="secondary" onClick={() => void handleRetry()} disabled={isRetrying}>
            {isRetrying ? t("usage.account.retrying") : t("usage.account.retry")}
          </Button>
        )}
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
  const dailyRowCount = dailyUsage?.length ?? 0;
  const projectRowCount = projectUsage?.length ?? 0;
  const pagedDailyUsage = paginateRows(dailyUsage ?? [], dailyPage, USAGE_TABLE_PAGE_SIZE);
  const pagedProjectUsage = paginateRows(projectUsage ?? [], projectPage, USAGE_TABLE_PAGE_SIZE);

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
        kicker={t("usage.account.kicker")}
        title={t("usage.account.title")}
        subtitle={t("usage.account.subtitle")}
        shellContextVisible
        actions={<Tabs value={days} options={DAY_TABS} onChange={setDays} ariaLabel={t("usage.account.windowAriaLabel")} />}
      />

      <DashboardErrorBoundary
        title={t("usage.account.boundaryTitle")}
        description={t("usage.account.boundaryDescription")}
        resetKey={days}
      >
        <Surface tone="tint" padding="compact" className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("usage.account.overviewEyebrow")}
              </p>
              <h2 className="mt-1 text-base font-semibold text-[var(--text-primary)]">{t("usage.account.overviewTitle")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("usage.account.overviewDescription")}
              </p>
            </div>
            <Button variant="secondary" size="sm" onClick={handleExportCsv} disabled={!canExportCsv}>
              {t("usage.account.exportCsv")}
            </Button>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <UsageMiniStat label={t("usage.account.window")} value={t("usage.account.lastDays", { days })} />
            <UsageMiniStat label={t("usage.account.projects")} value={formatDashboardNumber(language, projectCount)} />
            <UsageMiniStat label={t("usage.account.models")} value={formatDashboardNumber(language, modelCount)} />
          </div>
        </Surface>

        <section className="grid gap-3 md:grid-cols-4">
          <MetricCard
            label={t("usage.account.inputTokens")}
            value={formatDashboardNumber(language, totalInput)}
            helper={t("usage.account.lastDays", { days })}
          />
          <MetricCard
            label={t("usage.account.outputTokens")}
            value={formatDashboardNumber(language, totalOutput)}
            helper={t("usage.account.lastDays", { days })}
            tone="accent"
          />
          <MetricCard
            label={t("usage.account.totalTokens")}
            value={formatDashboardNumber(language, totalInput + totalOutput)}
            helper={`${formatDashboardNumber(language, requestCount)} ${t("usage.shared.requestsUnit")}`}
          />
          <MetricCard
            label={t("usage.account.projects")}
            value={formatDashboardNumber(language, projectCount)}
            helper={t("usage.account.activeInWindow")}
          />
        </section>

        <section className="grid gap-4 2xl:grid-cols-[minmax(0,1.04fr)_minmax(0,0.96fr)]">
          <Surface padding="compact" className="min-w-0 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  {t("usage.account.trendEyebrow")}
                </p>
                <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("usage.account.trendTitle")}</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("usage.account.trendDescription")}
                </p>
              </div>
              <span className="text-xs font-medium text-[var(--text-tertiary)]">
                {formatDashboardNumber(language, dailyRowCount)} {t(dailyRowCount === 1 ? "usage.account.rowSingular" : "usage.account.rowPlural")}
              </span>
            </div>

            {dailyRowCount === 0 ? (
              <EmptyState
                title={t("usage.account.noWindowTitle")}
                description={t("usage.account.noWindowDescription")}
              />
            ) : (
              <>
                <div className="md:hidden">
                  <div className="mb-3 flex items-center justify-end">
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={() => setMobileTrendExpanded((current) => !current)}
                    >
                      {mobileTrendExpanded ? t("usage.account.hideTrend") : t("usage.account.showTrend")}
                    </Button>
                  </div>
                  {mobileTrendExpanded ? (
                    <div className="mb-4">
                      <TrendChart data={chartData} title="" color="#202320" height={200} language={language} />
                    </div>
                  ) : null}
                  <UsageDailyMobileList rows={pagedDailyUsage} />
                  <TablePagination
                    page={dailyPage}
                    pageSize={USAGE_TABLE_PAGE_SIZE}
                    total={dailyRowCount}
                    itemLabel={t(dailyRowCount === 1 ? "usage.account.rowSingular" : "usage.account.rowPlural")}
                    onPageChange={setDailyPage}
                  />
                </div>
                <div className="hidden md:block">
                  <TrendChart data={chartData} title="" color="#202320" height={220} language={language} />
                  <DataTable
                    ariaLabel={t("usage.account.dailyAria")}
                    columns={dailyColumns}
                    rows={pagedDailyUsage}
                    getRowKey={(row) => getUsageRowKey(row)}
                    density="compact"
                  />
                  <TablePagination
                    page={dailyPage}
                    pageSize={USAGE_TABLE_PAGE_SIZE}
                    total={dailyRowCount}
                    itemLabel={t(dailyRowCount === 1 ? "usage.account.rowSingular" : "usage.account.rowPlural")}
                    onPageChange={setDailyPage}
                  />
                </div>
              </>
            )}
          </Surface>

          <Surface padding="compact" className="min-w-0 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  {t("usage.account.breakdownEyebrow")}
                </p>
                <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("usage.account.breakdownTitle")}</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("usage.account.breakdownDescription")}
                </p>
              </div>
              <span className="text-xs font-medium text-[var(--text-tertiary)]">
                {formatDashboardNumber(language, projectRowCount)} {t(projectRowCount === 1 ? "usage.account.projectSingular" : "usage.account.projectPlural")}
              </span>
            </div>

            {projectRowCount === 0 ? (
              <EmptyState
                title={t("usage.account.noBreakdownTitle")}
                description={t("usage.account.noBreakdownDescription")}
              />
            ) : (
              <>
                <div className="md:hidden">
                  <UsageProjectMobileList rows={pagedProjectUsage} />
                  <TablePagination
                    page={projectPage}
                    pageSize={USAGE_TABLE_PAGE_SIZE}
                    total={projectRowCount}
                    itemLabel={t(projectRowCount === 1 ? "usage.account.projectSingular" : "usage.account.projectPlural")}
                    onPageChange={setProjectPage}
                  />
                </div>
                <div className="hidden md:block">
                  <DataTable
                    ariaLabel={t("usage.account.breakdownAria")}
                    columns={projectColumns}
                    rows={pagedProjectUsage}
                    getRowKey={(row) => getUsageRowKey(row)}
                    density="compact"
                  />
                  <TablePagination
                    page={projectPage}
                    pageSize={USAGE_TABLE_PAGE_SIZE}
                    total={projectRowCount}
                    itemLabel={t(projectRowCount === 1 ? "usage.account.projectSingular" : "usage.account.projectPlural")}
                    onPageChange={setProjectPage}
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

function paginateRows<T>(rows: T[], page: number, pageSize: number) {
  const start = (page - 1) * pageSize;
  return rows.slice(start, start + pageSize);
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
