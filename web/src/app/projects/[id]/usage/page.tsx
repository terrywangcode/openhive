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
import { Tabs, type TabOption } from "@/components/ui/tabs";
import { projectsApi } from "@/lib/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardCurrency, formatDashboardNumber } from "@/lib/dashboard-format";
import type { TokenUsageDayRow, TokenUsageScopeRow } from "@/types/api";

const DAY_OPTIONS = [7, 14, 30] as const;
const DAY_TABS: readonly TabOption<(typeof DAY_OPTIONS)[number]>[] = DAY_OPTIONS.map((day) => ({
  value: day,
  label: `${day}d`,
}));

const COPY = {
  en: {
    loading: "Loading usage...",
    failed: "Failed to load usage.",
    subtitle: "Track project usage by day, agent, and session in one reporting view.",
    windowTitle: "Usage window",
    windowDescription: "Review model usage for the last {days} days across this project.",
    ariaLabel: "Project usage window",
    inputTokens: "Input tokens",
    outputTokens: "Output tokens",
    models: "Models",
    requests: "Requests",
    promptAndContext: "Prompt and context input",
    modelResponses: "Model responses",
    distinctModels: "Distinct models used",
    acrossAgents: "Across all agents",
    dailyTitle: "Daily Usage by Model",
    dailyDescription: "Roll up the selected window by day and model so usage changes are easy to spot.",
    dailyAria: "Project daily usage",
    noWindowTitle: "No usage data for this window",
    noWindowDescription: "This project has not recorded token usage in the selected time window yet.",
    dayWindow: "{days} day window",
    agentTitle: "Agent Breakdown",
    agentDescription: "Compare which agents account for the most request volume and token usage.",
    agentAria: "Agent usage breakdown",
    noAgentTitle: "No agent usage yet",
    noAgentDescription: "Agent-level token usage appears here after the project records LLM traffic.",
    sessionTitle: "Session Breakdown",
    sessionDescription: "Inspect usage at the session level when you need to trace activity more closely.",
    sessionAria: "Session usage breakdown",
    noSessionTitle: "No session-linked token usage yet",
    noSessionDescription: "Session rows appear once this project generates tracked conversation usage.",
    day: "Day",
    input: "Input",
    output: "Output",
    total: "Total",
    model: "Model",
    scope: "Scope",
    cost: "Cost",
  },
  "zh-CN": {
    loading: "正在加载使用情况...",
    failed: "无法加载使用情况。",
    subtitle: "在同一视图中按日期、Agent 和会话跟踪项目使用情况。",
    windowTitle: "使用时间窗口",
    windowDescription: "查看该项目最近 {days} 天的模型使用情况。",
    ariaLabel: "项目使用时间窗口",
    inputTokens: "输入 Token",
    outputTokens: "输出 Token",
    models: "模型",
    requests: "请求数",
    promptAndContext: "提示词与上下文输入",
    modelResponses: "模型响应",
    distinctModels: "不同模型数",
    acrossAgents: "覆盖所有 Agent",
    dailyTitle: "按模型查看每日使用量",
    dailyDescription: "按天和模型汇总所选窗口，便于发现使用变化。",
    dailyAria: "项目每日使用量",
    noWindowTitle: "该窗口暂无使用数据",
    noWindowDescription: "该项目在所选时间窗口内尚未记录任何 Token 使用数据。",
    dayWindow: "{days} 天窗口",
    agentTitle: "Agent 拆分",
    agentDescription: "比较哪些 Agent 占用了最多请求量和 Token。",
    agentAria: "Agent 使用量拆分",
    noAgentTitle: "暂无 Agent 使用数据",
    noAgentDescription: "当项目记录到 LLM 流量后，这里会显示 Agent 级使用情况。",
    sessionTitle: "会话拆分",
    sessionDescription: "需要更细粒度追踪时，可在会话级查看使用情况。",
    sessionAria: "会话使用量拆分",
    noSessionTitle: "暂无会话关联使用数据",
    noSessionDescription: "项目生成带跟踪的会话使用数据后，这里会出现对应行。",
    day: "日期",
    input: "输入",
    output: "输出",
    total: "总计",
    model: "模型",
    scope: "范围",
    cost: "成本",
  },
} as const;

export default function ProjectUsagePage() {
  const params = useParams();
  const projectId = params.id as string;
  const [days, setDays] = useState<(typeof DAY_OPTIONS)[number]>(7);
  const { language } = useDashboardLanguage();
  const copy = COPY[language];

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
        header: copy.day,
        width: "w-[22%] min-w-[9rem]",
        renderCell: (row) => <DataCellText primary={row.date} secondary={row.model} />,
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
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.input_tokens + row.output_tokens)} align="right" />,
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

  const scopeColumns = useMemo<DataTableColumn<TokenUsageScopeRow>[]>(
    () => [
      {
        key: "scope",
        header: copy.scope,
        width: "w-[28%] min-w-[14rem]",
        renderCell: (row) => <DataCellText primary={row.scope_id} secondary={row.model} primaryMono secondaryTruncate />,
      },
      {
        key: "requests",
        header: copy.requests,
        width: "w-[14%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.request_count)} align="right" />,
      },
      {
        key: "input",
        header: copy.input,
        width: "w-[14%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.input_tokens)} align="right" />,
      },
      {
        key: "output",
        header: copy.output,
        width: "w-[14%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.output_tokens)} align="right" />,
      },
      {
        key: "cost",
        header: copy.cost,
        width: "w-[14%] min-w-[8rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardCurrency(language, row.estimated_cost_usd)} align="right" />,
      },
      {
        key: "total",
        header: copy.total,
        width: "w-[16%] min-w-[9rem]",
        align: "right",
        renderCell: (row) => <DataCellText primary={formatDashboardNumber(language, row.input_tokens + row.output_tokens)} align="right" />,
      },
    ],
    [copy, language],
  );

  if (projectPending || usagePending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{copy.loading}</div>
      </div>
    );
  }

  if (projectError || dailyUsageError || agentUsageError || sessionUsageError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">{copy.failed}</div>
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
      projectId={projectId}
      title={project.project_name}
      subtitle={copy.subtitle}
    >
      <Surface className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-[var(--text-primary)]">{copy.windowTitle}</p>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {copy.windowDescription.replace("{days}", String(days))}
            </p>
          </div>
          <Tabs value={days} options={DAY_TABS} onChange={setDays} ariaLabel={copy.ariaLabel} />
        </div>

        <div className="grid gap-4 md:grid-cols-4">
          <MetricCard label={copy.inputTokens} value={formatDashboardNumber(language, totalInput)} helper={copy.promptAndContext} />
          <MetricCard label={copy.outputTokens} value={formatDashboardNumber(language, totalOutput)} helper={copy.modelResponses} />
          <MetricCard label={copy.models} value={String(modelCount)} helper={copy.distinctModels} />
          <MetricCard label={copy.requests} value={formatDashboardNumber(language, requestCount)} helper={copy.acrossAgents} />
        </div>
      </Surface>

      <UsageSurface
        title={copy.dailyTitle}
        description={copy.dailyDescription}
        rows={dailyUsage ?? []}
        ariaLabel={copy.dailyAria}
        columns={dailyColumns}
        emptyTitle={copy.noWindowTitle}
        emptyDescription={copy.noWindowDescription}
        trailing={<Chip tone="neutral">{copy.dayWindow.replace("{days}", String(days))}</Chip>}
      />

      <section className="grid gap-6 xl:grid-cols-2">
        <UsageSurface
          title={copy.agentTitle}
          description={copy.agentDescription}
          rows={agentUsage ?? []}
          ariaLabel={copy.agentAria}
          columns={scopeColumns}
          emptyTitle={copy.noAgentTitle}
          emptyDescription={copy.noAgentDescription}
        />
        <UsageSurface
          title={copy.sessionTitle}
          description={copy.sessionDescription}
          rows={sessionUsage ?? []}
          ariaLabel={copy.sessionAria}
          columns={scopeColumns}
          emptyTitle={copy.noSessionTitle}
          emptyDescription={copy.noSessionDescription}
        />
      </section>
    </ProjectWorkspaceShell>
  );
}

function UsageSurface<Row extends TokenUsageDayRow | TokenUsageScopeRow>({
  title,
  description,
  rows,
  ariaLabel,
  columns,
  emptyTitle,
  emptyDescription,
  trailing,
}: {
  title: string;
  description: string;
  rows: Row[];
  ariaLabel: string;
  columns: DataTableColumn<Row>[];
  emptyTitle: string;
  emptyDescription: string;
  trailing?: ReactNode;
}) {
  return (
    <Surface className="space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">{description}</p>
        </div>
        {trailing ?? null}
      </div>
      {rows.length === 0 ? (
        <EmptyState title={emptyTitle} description={emptyDescription} />
      ) : (
        <DataTable ariaLabel={ariaLabel} columns={columns} rows={rows} getRowKey={getUsageRowKey} />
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
