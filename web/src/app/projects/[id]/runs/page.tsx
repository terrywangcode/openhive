"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { DashboardErrorBoundary } from "@/components/ui/error-boundary";
import { PageLoader } from "@/components/ui/page-loader";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { TablePagination } from "@/components/ui/table-pagination";
import { TableToolbar } from "@/components/ui/table-toolbar";
import { projectsApi } from "@/lib/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardNumber } from "@/lib/dashboard-format";
import { getSampleRuns } from "@/lib/sample-workspace";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";
import { hasRunFilters } from "@/lib/project-console-toolbar-state";
import { SampleRunsIntro } from "../sample-workspace-sections";
import type { AgentRunListItem, AgentRunPage } from "@/types/api";

const PAGE_SIZE = 100;

export default function ProjectRunsPage() {
  const params = useParams();
  const projectId = params.id as string;
  const { language, t } = useDashboardLanguage();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);
  const [agentId, setAgentId] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const offset = (page - 1) * PAGE_SIZE;

  const statusOptions = [
    { value: "", label: t("projectRuns.status.all") },
    { value: "completed", label: t("projectRuns.status.completed") },
    { value: "failed", label: t("projectRuns.status.failed") },
    { value: "running", label: t("projectRuns.status.running") },
  ];

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: !sampleWorkspace,
  });

  const { data: runsPage, isPending: runsPending, error: runsError } = useQuery({
    queryKey: ["project-runs", projectId, agentId, status, page],
    queryFn: () =>
      projectsApi.listRuns(projectId, {
        agentId: agentId || undefined,
        status: status || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    enabled: !sampleWorkspace,
  });

  const effectiveProject = sampleWorkspace?.project ?? project;
  const filteredSampleRuns = useMemo(() => (
    sampleWorkspace
      ? getSampleRuns(sampleWorkspace).filter((run) => (
        (agentId.length === 0 || run.agent_id === agentId)
        && (status.length === 0 || run.status === status)
      ))
      : []
  ), [agentId, sampleWorkspace, status]);
  const sampleRunsPage = useMemo<AgentRunPage | undefined>(() => (
    sampleWorkspace
      ? {
        items: filteredSampleRuns.slice(offset, offset + PAGE_SIZE),
        total_count: filteredSampleRuns.length,
      }
      : undefined
  ), [filteredSampleRuns, offset, sampleWorkspace]);
  const effectiveRunsPage = sampleWorkspace ? sampleRunsPage : runsPage;
  const effectiveRuns = effectiveRunsPage?.items ?? [];
  const paginationTotal = effectiveRunsPage?.total_count ?? 0;

  const runColumns = useMemo<DataTableColumn<AgentRunListItem>[]>(
    () => [
      {
        key: "run",
        header: t("projectRuns.page.run"),
        width: "w-[26%] min-w-[14rem]",
        renderCell: (run) => (
          <DataCellText
            primary={run.run_id}
            secondary={run.trace_id ? t("projectRuns.page.traceLabel", { traceId: run.trace_id }) : t("projectRuns.page.noTrace")}
            primaryMono
            secondaryMono
            primaryTruncate
            secondaryTruncate
          />
        ),
      },
      {
        key: "agent",
        header: t("projectRuns.page.agent"),
        width: "w-[18%] min-w-[11rem]",
        renderCell: (run) => (
          <DataCellText
            primary={run.agent_id}
            secondary={formatRole(run.role, t)}
            primaryTruncate
            secondaryTruncate
          />
        ),
      },
      {
        key: "status",
        header: t("projectRuns.page.status"),
        width: "w-[14%] min-w-[9rem]",
        renderCell: (run) => <RunStatusChip status={run.status} label={statusLabel(run.status, t)} />,
      },
      {
        key: "source",
        header: t("projectRuns.page.source"),
        width: "w-[16%] min-w-[10rem]",
        renderCell: (run) => (
          <DataCellText
            primary={formatInvocationSource(run.invocation_source)}
            secondary={run.sender_name ?? t("projectRuns.page.unknownSender")}
          />
        ),
      },
      {
        key: "tokens",
        header: t("projectRuns.page.tokens"),
        width: "w-[16%] min-w-[10rem]",
        renderCell: (run) => {
          const llmSummaryKey = run.tool_calls === 1
            ? "projectRuns.page.llmToolSummary"
            : "projectRuns.page.llmToolSummaryPlural";
          return (
            <DataCellText
              primary={formatDashboardNumber(language, run.total_input_tokens + run.total_output_tokens)}
              secondary={t(llmSummaryKey, {
                llm: formatDashboardNumber(language, run.llm_calls),
                tool: formatDashboardNumber(language, run.tool_calls),
              })}
              align="right"
            />
          );
        },
      },
      {
        key: "open",
        header: t("projectRuns.page.open"),
        width: "w-[10%] min-w-[8rem]",
        renderCell: (run) => <ActionLink href={`/projects/${projectId}/runs/${run.run_id}`}>{t("projectRuns.page.openRun")}</ActionLink>,
      },
    ],
    [language, projectId, t],
  );

  if ((!sampleWorkspace && projectPending) || (!sampleWorkspace && runsPending)) {
    return <PageLoader title={t("projectRuns.page.loadingTitle")} description={t("projectRuns.page.loadingDescription")} />;
  }

  if (projectError || runsError || !effectiveProject) {
    return <EmptyState title={t("projectRuns.page.errorTitle")} description={t("projectRuns.page.errorDescription")} tone="danger" />;
  }

  const agentOptions = [
    { value: "", label: t("projectRuns.page.allAgents") },
    ...effectiveProject.agents.map((agent) => ({
      value: agent.agent_id,
      label: `${formatRole(agent.agent_type, t)} · ${agent.agent_id}`,
    })),
  ];
  const totalRuns = effectiveRuns?.length ?? 0;
  const completedRuns = effectiveRuns?.filter((run) => run.status === "completed").length ?? 0;
  const runningRuns = effectiveRuns?.filter((run) => run.status === "running").length ?? 0;
  const totalTokens = effectiveRuns?.reduce((sum, run) => sum + run.total_input_tokens + run.total_output_tokens, 0) ?? 0;
  const hasActiveFilters = hasRunFilters({ agentId, status });

  return (
    <ProjectWorkspaceShell
      project={effectiveProject}
      projectId={projectId}
      title={effectiveProject.project_name}
      subtitle={sampleWorkspace ? t("projectRuns.page.sampleSubtitle") : t("projectRuns.page.defaultSubtitle")}
      actions={sampleWorkspace
        ? <ActionLink href="/audit?scope=project&projectId=sample-customer-signal-monitor" className="w-full justify-center sm:w-auto">{t("projectRuns.page.openAudit")}</ActionLink>
        : <ActionLink href={`/projects/${projectId}/local-chat`} className="w-full justify-center sm:w-auto">{t("projectRuns.page.openLocalChat")}</ActionLink>}
    >
      <DashboardErrorBoundary
        title={t("projectRuns.page.boundaryTitle")}
        description={t("projectRuns.page.boundaryDescription")}
        resetKey={`${projectId}:${agentId}:${status}:${page}`}
      >
        {sampleWorkspace ? (
          <SampleRunsIntro
            sampleWorkspace={sampleWorkspace}
            language={language}
            filteredRuns={effectiveRuns ?? []}
          />
        ) : null}
        <section className="grid gap-4 md:grid-cols-4">
          <MetricCard label={t("projectRuns.page.runs")} value={formatDashboardNumber(language, totalRuns)} helper={t("projectRuns.page.currentFilteredWindow")} />
          <MetricCard label={t("projectRuns.page.completed")} value={formatDashboardNumber(language, completedRuns)} helper={t("projectRuns.page.finishedSuccessfully")} />
          <MetricCard label={t("projectRuns.page.running")} value={formatDashboardNumber(language, runningRuns)} helper={t("projectRuns.page.stillInProgress")} />
          <MetricCard label={t("projectRuns.page.totalTokens")} value={formatDashboardNumber(language, totalTokens)} helper={t("projectRuns.page.inputPlusOutput")} />
        </section>

        <Surface className="space-y-5">
          <TableToolbar
            leading={(
              <div>
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectRuns.page.runHistory")}</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">{t("projectRuns.page.runHistoryDescription")}</p>
              </div>
            )}
            trailing={(
              <>
                <Chip tone="neutral">
                  {t(totalRuns === 1 ? "projectRuns.page.runCountSingular" : "projectRuns.page.runCount", {
                    count: formatDashboardNumber(language, totalRuns),
                  })}
                </Chip>
                {hasActiveFilters ? <Chip tone="warning">{t("projectRuns.page.filteredView")}</Chip> : null}
                <Chip tone={runningRuns > 0 ? "warning" : "success"}>
                  {formatDashboardNumber(language, runningRuns)} {t("projectRuns.page.running").toLowerCase()}
                </Chip>
              </>
            )}
          >
            <SelectField
              label={t("projectRuns.page.agentLabel")}
              value={agentId}
              onChange={(event) => {
                setAgentId(event.target.value);
                setPage(1);
              }}
              options={agentOptions}
              controlSize="sm"
            />
            <SelectField
              label={t("projectRuns.page.status")}
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                setPage(1);
              }}
              options={statusOptions}
              controlSize="sm"
            />
            <div className="flex w-full items-end sm:w-auto">
              <Button
                variant="secondary"
                size="sm"
                className="w-full justify-center sm:w-auto"
                disabled={!hasActiveFilters}
                onClick={() => {
                  setAgentId("");
                  setStatus("");
                  setPage(1);
                }}
              >
                {t("projectRuns.page.clearFilters")}
              </Button>
            </div>
          </TableToolbar>

          {effectiveRuns.length === 0 ? (
            <EmptyState
              title={t("projectRuns.page.noRunsTitle")}
              description={t("projectRuns.page.noRunsDescription")}
              actions={hasActiveFilters ? (
                <>
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setAgentId("");
                      setStatus("");
                      setPage(1);
                    }}
                  >
                    {t("projectRuns.page.clearFilters")}
                  </Button>
                  <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">
                    {t("projectRuns.page.openLocalChat")}
                  </ActionLink>
                </>
              ) : (
                <ActionLink href={`/projects/${projectId}/local-chat`} variant="accent">
                  {t("projectRuns.page.openLocalChat")}
                </ActionLink>
              )}
            />
          ) : (
            <DataTable
              ariaLabel={t("projectRuns.page.ariaLabel")}
              columns={runColumns}
              rows={effectiveRuns}
              getRowKey={(run) => run.run_id}
            />
          )}

          {effectiveRuns.length > 0 ? (
            <TablePagination
              page={page}
              pageSize={PAGE_SIZE}
              total={paginationTotal}
              onPageChange={setPage}
              itemLabel={t("projectRuns.page.paginationLabel")}
            />
          ) : null}
        </Surface>
      </DashboardErrorBoundary>
    </ProjectWorkspaceShell>
  );
}

function RunStatusChip({ status, label }: { status: string; label: string }) {
  const tone = status === "completed"
    ? "success"
    : status === "failed"
      ? "danger"
      : status === "running"
        ? "warning"
        : "neutral";

  return <Chip tone={tone}>{label}</Chip>;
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

function formatRole(role: string, t: ReturnType<typeof useDashboardLanguage>["t"]) {
  const labels: Record<string, string> = {
    keeper: t("projectCommon.agentType.keeper"),
    scout: t("projectCommon.agentType.scout"),
  };
  return labels[role] ?? (role.charAt(0).toUpperCase() + role.slice(1));
}

function formatInvocationSource(source: string) {
  return source.replaceAll("_", " ");
}

function statusLabel(status: string, t: ReturnType<typeof useDashboardLanguage>["t"]) {
  const map: Record<string, "projectRuns.status.completed" | "projectRuns.status.failed" | "projectRuns.status.running"> = {
    completed: "projectRuns.status.completed",
    failed: "projectRuns.status.failed",
    running: "projectRuns.status.running",
  };
  return map[status] ? t(map[status]) : status;
}
