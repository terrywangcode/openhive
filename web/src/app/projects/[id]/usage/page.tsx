"use client";

import type { ReactNode } from "react";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Surface } from "@/components/ui/surface";
import { TablePagination } from "@/components/ui/table-pagination";
import { Tabs, type TabOption } from "@/components/ui/tabs";
import { projectsApi } from "@/lib/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardCurrency, formatDashboardNumber } from "@/lib/dashboard-format";
import type { TokenUsageDayRow, TokenUsageScopeRow } from "@/types/api";
import {
  ProjectUsageBreakdownGrid,
  ProjectUsageScopeMobileList,
  UsageScopeCell,
} from "./usage-layout";

const DAY_OPTIONS = [7, 14, 30] as const;
const DAY_TABS: readonly TabOption<(typeof DAY_OPTIONS)[number]>[] = DAY_OPTIONS.map((day) => ({
  value: day,
  label: `${day}d`,
}));
const USAGE_TABLE_PAGE_SIZE = 10;

export default function ProjectUsagePage() {
  const params = useParams();
  const projectId = params.id as string;
  const [days, setDays] = useState<(typeof DAY_OPTIONS)[number]>(7);
  const [dailyPage, setDailyPage] = useState(1);
  const [agentPage, setAgentPage] = useState(1);
  const [sessionPage, setSessionPage] = useState(1);
  const { language, t } = useDashboardLanguage();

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
        header: t("usage.shared.day"),
        width: "w-[22%] min-w-[9rem]",
        renderCell: (row) => <DataCellText primary={row.date} secondary={row.model} />,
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
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.input_tokens + row.output_tokens)} align="right" />,
      },
      {
        key: "model",
        header: t("usage.shared.model"),
        width: "w-[24%] min-w-[12rem]",
        renderCell: (row) => <DataCellText primary={row.model} primaryTruncate />,
      },
    ],
    [language, t],
  );

  const handleDaysChange = (nextDays: (typeof DAY_OPTIONS)[number]) => {
    setDailyPage(1);
    setAgentPage(1);
    setSessionPage(1);
    setDays(nextDays);
  };

  const scopeColumns = useMemo<DataTableColumn<TokenUsageScopeRow>[]>(
    () => [
      {
        key: "scope",
        header: t("projectUsage.scope"),
        width: "w-[34%] min-w-[10rem]",
        renderCell: (row) => <UsageScopeCell row={row} />,
      },
      {
        key: "requests",
        header: t("projectUsage.requests"),
        width: "w-[13%] min-w-[5.75rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.request_count)} align="right" />,
      },
      {
        key: "input",
        header: t("usage.shared.input"),
        width: "w-[13%] min-w-[5.75rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.input_tokens)} align="right" />,
      },
      {
        key: "output",
        header: t("usage.shared.output"),
        width: "w-[13%] min-w-[5.75rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.output_tokens)} align="right" />,
      },
      {
        key: "cost",
        header: t("usage.shared.cost"),
        width: "w-[13%] min-w-[5.75rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardCurrency(language, row.estimated_cost_usd)} align="right" />,
      },
      {
        key: "total",
        header: t("usage.shared.total"),
        width: "w-[14%] min-w-[6.5rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.input_tokens + row.output_tokens)} align="right" />,
      },
    ],
    [language, t],
  );

  if (projectPending || usagePending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{t("projectUsage.loading")}</div>
      </div>
    );
  }

  if (projectError || dailyUsageError || agentUsageError || sessionUsageError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">{t("projectUsage.failed")}</div>
      </div>
    );
  }

  const totalInput = (dailyUsage ?? []).reduce((sum, row) => sum + row.input_tokens, 0);
  const totalOutput = (dailyUsage ?? []).reduce((sum, row) => sum + row.output_tokens, 0);
  const modelCount = new Set((dailyUsage ?? []).map((row) => row.model)).size;
  const requestCount = (agentUsage ?? []).reduce((sum, row) => sum + row.request_count, 0);
  const dailyRows = dailyUsage ?? [];
  const agentRows = agentUsage ?? [];
  const sessionRows = sessionUsage ?? [];
  const pagedDailyRows = paginateRows(dailyRows, dailyPage, USAGE_TABLE_PAGE_SIZE);
  const pagedAgentRows = paginateRows(agentRows, agentPage, USAGE_TABLE_PAGE_SIZE);
  const pagedSessionRows = paginateRows(sessionRows, sessionPage, USAGE_TABLE_PAGE_SIZE);
  const dailyItemLabel = t(dailyRows.length === 1 ? "projectUsage.rowSingular" : "projectUsage.rowPlural");
  const agentItemLabel = t(agentRows.length === 1 ? "projectUsage.rowSingular" : "projectUsage.rowPlural");
  const sessionItemLabel = t(sessionRows.length === 1 ? "projectUsage.rowSingular" : "projectUsage.rowPlural");

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle={t("projectUsage.subtitle")}
      actions={(
        <>
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("projectUsage.openLocalChat")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("projectUsage.openConfiguration")}</ActionLink>
        </>
      )}
    >
      <Surface className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-[var(--text-primary)]">{t("projectUsage.windowTitle")}</p>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {t("projectUsage.windowDescription", { days })}
            </p>
          </div>
          <Tabs value={days} options={DAY_TABS} onChange={handleDaysChange} ariaLabel={t("projectUsage.windowAriaLabel")} />
        </div>

        <div className="grid gap-4 md:grid-cols-4">
          <MetricCard label={t("projectUsage.inputTokens")} value={formatDashboardNumber(language, totalInput)} helper={t("projectUsage.promptAndContext")} />
          <MetricCard label={t("projectUsage.outputTokens")} value={formatDashboardNumber(language, totalOutput)} helper={t("projectUsage.modelResponses")} />
          <MetricCard label={t("projectUsage.models")} value={String(modelCount)} helper={t("projectUsage.distinctModels")} />
          <MetricCard label={t("projectUsage.requests")} value={formatDashboardNumber(language, requestCount)} helper={t("projectUsage.acrossAgents")} />
        </div>
      </Surface>

      <UsageSurface
        title={t("projectUsage.dailyTitle")}
        description={t("projectUsage.dailyDescription")}
        rows={pagedDailyRows}
        totalRows={dailyRows.length}
        page={dailyPage}
        pageSize={USAGE_TABLE_PAGE_SIZE}
        itemLabel={dailyItemLabel}
        onPageChange={setDailyPage}
        ariaLabel={t("projectUsage.dailyAria")}
        columns={dailyColumns}
        emptyTitle={t("projectUsage.noWindowTitle")}
        emptyDescription={t("projectUsage.noWindowDescription")}
        emptyActions={(
          <>
            <ActionLink href={`/projects/${projectId}/local-chat`} variant="accent">{t("projectUsage.openLocalChat")}</ActionLink>
            <ActionLink href={`/projects/${projectId}/runs`} variant="subtle">{t("projectUsage.openRuns")}</ActionLink>
          </>
        )}
        trailing={(
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Chip tone="neutral">{t("projectUsage.dayWindow", { days })}</Chip>
            <ActionLink href={`/projects/${projectId}/runs`} variant="subtle">{t("projectUsage.openRuns")}</ActionLink>
          </div>
        )}
      />

      <ProjectUsageBreakdownGrid>
        <UsageSurface
          title={t("projectUsage.agentTitle")}
          description={t("projectUsage.agentDescription")}
          rows={pagedAgentRows}
          totalRows={agentRows.length}
          page={agentPage}
          pageSize={USAGE_TABLE_PAGE_SIZE}
          itemLabel={agentItemLabel}
          onPageChange={setAgentPage}
          ariaLabel={t("projectUsage.agentAria")}
          columns={scopeColumns}
          mobileContent={<ProjectUsageScopeMobileList rows={pagedAgentRows} />}
          emptyTitle={t("projectUsage.noAgentTitle")}
          emptyDescription={t("projectUsage.noAgentDescription")}
          emptyActions={<ActionLink href={`/projects/${projectId}/runs`} variant="subtle">{t("projectUsage.openRuns")}</ActionLink>}
          trailing={<ActionLink href={`/projects/${projectId}/runs`} variant="subtle">{t("projectUsage.openRuns")}</ActionLink>}
        />
        <UsageSurface
          title={t("projectUsage.sessionTitle")}
          description={t("projectUsage.sessionDescription")}
          rows={pagedSessionRows}
          totalRows={sessionRows.length}
          page={sessionPage}
          pageSize={USAGE_TABLE_PAGE_SIZE}
          itemLabel={sessionItemLabel}
          onPageChange={setSessionPage}
          ariaLabel={t("projectUsage.sessionAria")}
          columns={scopeColumns}
          mobileContent={<ProjectUsageScopeMobileList rows={pagedSessionRows} />}
          emptyTitle={t("projectUsage.noSessionTitle")}
          emptyDescription={t("projectUsage.noSessionDescription")}
          emptyActions={<ActionLink href={`/projects/${projectId}/sessions`} variant="subtle">{t("projectUsage.openSessions")}</ActionLink>}
          trailing={<ActionLink href={`/projects/${projectId}/sessions`} variant="subtle">{t("projectUsage.openSessions")}</ActionLink>}
        />
      </ProjectUsageBreakdownGrid>
    </ProjectWorkspaceShell>
  );
}

function UsageSurface<Row extends TokenUsageDayRow | TokenUsageScopeRow>({
  title,
  description,
  rows,
  totalRows,
  page,
  pageSize,
  itemLabel,
  onPageChange,
  ariaLabel,
  columns,
  mobileContent,
  emptyTitle,
  emptyDescription,
  emptyActions,
  trailing,
}: {
  title: string;
  description: string;
  rows: Row[];
  totalRows: number;
  page: number;
  pageSize: number;
  itemLabel: string;
  onPageChange: (page: number) => void;
  ariaLabel: string;
  columns: DataTableColumn<Row>[];
  mobileContent?: ReactNode;
  emptyTitle: string;
  emptyDescription: string;
  emptyActions?: ReactNode;
  trailing?: ReactNode;
}) {
  return (
    <Surface className="min-w-0 space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">{description}</p>
        </div>
        {trailing ?? null}
      </div>
      {totalRows === 0 ? (
        <EmptyState title={emptyTitle} description={emptyDescription} actions={emptyActions} />
      ) : (
        <>
          {mobileContent ? <div className="lg:hidden">{mobileContent}</div> : null}
          <div className={mobileContent ? "hidden lg:block" : undefined}>
            <DataTable ariaLabel={ariaLabel} columns={columns} rows={rows} getRowKey={getUsageRowKey} />
          </div>
          <TablePagination
            page={page}
            pageSize={pageSize}
            total={totalRows}
            itemLabel={itemLabel}
            onPageChange={onPageChange}
          />
        </>
      )}
    </Surface>
  );
}

function MetricCard({ label, value, helper }: { label: string; value: string; helper: string }) {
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

function paginateRows<T>(rows: T[], page: number, pageSize: number) {
  const start = (page - 1) * pageSize;
  return rows.slice(start, start + pageSize);
}
