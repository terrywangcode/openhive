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
import { TableToolbar } from "@/components/ui/table-toolbar";
import { projectsApi } from "@/lib/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { getSampleRuns } from "@/lib/sample-workspace";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";
import { SampleRunsIntro } from "../sample-workspace-sections";
import type { AgentRunListItem } from "@/types/api";

const RUN_STATUS_OPTIONS = [
  { value: "", label: "All statuses" },
  { value: "completed", label: "Completed" },
  { value: "failed", label: "Failed" },
  { value: "running", label: "Running" },
] as const;

export default function ProjectRunsPage() {
  const params = useParams();
  const projectId = params.id as string;
  const { language } = useDashboardLanguage();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);
  const [agentId, setAgentId] = useState("");
  const [status, setStatus] = useState("");

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: !sampleWorkspace,
  });

  const { data: runs, isPending: runsPending, error: runsError } = useQuery({
    queryKey: ["project-runs", projectId, agentId, status],
    queryFn: () =>
      projectsApi.listRuns(projectId, {
        agentId: agentId || undefined,
        status: status || undefined,
        limit: 100,
      }),
    enabled: !sampleWorkspace,
  });

  const effectiveProject = sampleWorkspace?.project ?? project;
  const effectiveRuns = sampleWorkspace
    ? getSampleRuns(sampleWorkspace).filter((run) => (
      (agentId.length === 0 || run.agent_id === agentId)
      && (status.length === 0 || run.status === status)
    ))
    : runs;

  const runColumns = useMemo<DataTableColumn<AgentRunListItem>[]>(
    () => [
      {
        key: "run",
        header: "Run",
        width: "w-[26%] min-w-[14rem]",
        renderCell: (run) => (
          <DataCellText
            primary={run.run_id}
            secondary={run.trace_id ? `trace ${run.trace_id}` : "No trace"}
            primaryMono
            secondaryMono
            primaryTruncate
            secondaryTruncate
          />
        ),
      },
      {
        key: "agent",
        header: "Agent",
        width: "w-[18%] min-w-[11rem]",
        renderCell: (run) => (
          <DataCellText
            primary={run.agent_id}
            secondary={formatRole(run.role)}
            primaryTruncate
            secondaryTruncate
            secondaryMono={false}
          />
        ),
      },
      {
        key: "status",
        header: "Status",
        width: "w-[14%] min-w-[9rem]",
        renderCell: (run) => <RunStatusChip status={run.status} />,
      },
      {
        key: "source",
        header: "Source",
        width: "w-[16%] min-w-[10rem]",
        renderCell: (run) => (
          <DataCellText primary={formatInvocationSource(run.invocation_source)} secondary={run.sender_name ?? "Unknown sender"} />
        ),
      },
      {
        key: "tokens",
        header: "Tokens",
        width: "w-[16%] min-w-[10rem]",
        renderCell: (run) => (
          <DataCellText
            primary={formatNumber(run.total_input_tokens + run.total_output_tokens)}
            secondary={`${run.llm_calls} LLM / ${run.tool_calls} tool`}
            align="right"
          />
        ),
      },
      {
        key: "open",
        header: "Open",
        width: "w-[10%] min-w-[8rem]",
        renderCell: (run) => <ActionLink href={`/projects/${projectId}/runs/${run.run_id}`}>Open run</ActionLink>,
      },
    ],
    [projectId],
  );

  if ((!sampleWorkspace && projectPending) || (!sampleWorkspace && runsPending)) {
    return (
      <PageLoader
        title="Loading run history"
        description="Preparing run records, status summaries, and trace links for this project."
      />
    );
  }

  if (projectError || runsError || !effectiveProject) {
    return (
      <EmptyState
        title="Failed to load runs"
        description="Project run history could not be loaded."
        tone="danger"
      />
    );
  }

  const agentOptions = [
    { value: "", label: "All agents" },
    ...effectiveProject.agents.map((agent) => ({
      value: agent.agent_id,
      label: `${formatRole(agent.agent_type)} · ${agent.agent_id}`,
    })),
  ];
  const totalRuns = effectiveRuns?.length ?? 0;
  const completedRuns = effectiveRuns?.filter((run) => run.status === "completed").length ?? 0;
  const runningRuns = effectiveRuns?.filter((run) => run.status === "running").length ?? 0;
  const totalTokens = effectiveRuns?.reduce((sum, run) => sum + run.total_input_tokens + run.total_output_tokens, 0) ?? 0;

  return (
    <ProjectWorkspaceShell
      project={effectiveProject}
      projectId={projectId}
      title={effectiveProject.project_name}
      subtitle={sampleWorkspace
        ? "Trace the sample evidence trail before you move into review and audit."
        : "Inspect project run history, token totals, and linked trace details from one view."}
      actions={sampleWorkspace ? <ActionLink href="/audit?scope=project&projectId=sample-customer-signal-monitor">Open audit</ActionLink> : undefined}
    >
      <DashboardErrorBoundary
        title="Run history unavailable"
        description="A run-history widget failed while rendering. Try again to recover this project view."
        resetKey={`${projectId}:${agentId}:${status}`}
      >
      {sampleWorkspace ? (
        <SampleRunsIntro
          sampleWorkspace={sampleWorkspace}
          language={language}
          filteredRuns={effectiveRuns ?? []}
        />
      ) : null}
      <section className="grid gap-4 md:grid-cols-4">
        <MetricCard label="Runs" value={String(totalRuns)} helper="Current filtered window" />
        <MetricCard label="Completed" value={String(completedRuns)} helper="Finished successfully" />
        <MetricCard label="Running" value={String(runningRuns)} helper="Still in progress" />
        <MetricCard label="Total tokens" value={formatNumber(totalTokens)} helper="Input plus output" />
      </section>

      <Surface className="space-y-5">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Run history</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Narrow by agent or status, then open a run to inspect inputs, tool activity, and trace details.
              </p>
            </div>
          )}
          trailing={(
            <>
              <Chip tone="neutral">{totalRuns} run{totalRuns === 1 ? "" : "s"}</Chip>
              <Chip tone={runningRuns > 0 ? "warning" : "success"}>{runningRuns} running</Chip>
            </>
          )}
        >
          <SelectField
            label="Agent"
            value={agentId}
            onChange={(event) => setAgentId(event.target.value)}
            options={agentOptions}
            controlSize="sm"
          />
          <SelectField
            label="Status"
            value={status}
            onChange={(event) => setStatus(event.target.value)}
            options={RUN_STATUS_OPTIONS.map((option) => ({ ...option }))}
            controlSize="sm"
          />
          <div className="flex items-end">
            <Button
              variant="secondary"
              size="sm"
              disabled={agentId.length === 0 && status.length === 0}
              onClick={() => {
                setAgentId("");
                setStatus("");
              }}
            >
              Clear filters
            </Button>
          </div>
        </TableToolbar>

        {!effectiveRuns || effectiveRuns.length === 0 ? (
          <EmptyState
            title="No runs found"
            description="Run records appear here after this project generates execution history."
          />
        ) : (
          <DataTable
            ariaLabel="Project runs"
            columns={runColumns}
            rows={effectiveRuns}
            getRowKey={(run) => run.run_id}
          />
        )}
      </Surface>
      </DashboardErrorBoundary>
    </ProjectWorkspaceShell>
  );
}

function RunStatusChip({ status }: { status: string }) {
  const tone = status === "completed"
    ? "success"
    : status === "failed"
      ? "danger"
      : status === "running"
        ? "warning"
        : "neutral";

  return <Chip tone={tone}>{status}</Chip>;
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

function formatRole(role: string) {
  return role.charAt(0).toUpperCase() + role.slice(1);
}

function formatInvocationSource(source: string) {
  return source.replaceAll("_", " ");
}

function formatNumber(value: number) {
  return new Intl.NumberFormat("en-US").format(value);
}
