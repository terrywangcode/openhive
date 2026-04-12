"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams, useSearchParams } from "next/navigation";
import { channelsApi, projectsApi } from "@/lib/api";
import { AgentCard, AgentStatusBadge } from "@/components/agent-status";
import { ChangeDiff } from "@/components/change-diff";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { TrendChart, TrendRangeSelector } from "@/components/trend-chart";
import { useE2eMocks } from "@/lib/e2e-mocks";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Surface } from "@/components/ui/surface";
import type { FeedbackRecord, KeeperPairingCodeInfo, ScoutInfo } from "@/types/api";

const FEEDBACK_SEVERITY_TONE: Record<FeedbackRecord["severity"], "danger" | "warning" | "neutral"> = {
  high: "danger",
  medium: "warning",
  low: "neutral",
};

const FEEDBACK_SEVERITY_LABEL: Record<FeedbackRecord["severity"], string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
};

export default function ProjectDetailPage() {
  const params = useParams();
  const searchParams = useSearchParams();
  const projectId = params.id as string;
  const e2eMocks = useE2eMocks();
  const [metricDays, setMetricDays] = useState(7);
  const [pairingCode, setPairingCode] = useState<KeeperPairingCodeInfo | null>(null);
  const [pairingError, setPairingError] = useState<string | null>(null);
  const [pairingCopyState, setPairingCopyState] = useState<"idle" | "copied" | "error">("idle");

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: !e2eMocks,
    refetchInterval: 30_000,
  });

  const metricsQuery = useQuery({
    queryKey: ["metrics", projectId, metricDays],
    queryFn: () => projectsApi.getMetrics(projectId, "negative_count", metricDays),
    enabled: !e2eMocks && !!projectQuery.data,
  });

  const changesQuery = useQuery({
    queryKey: ["changes", projectId],
    queryFn: () => projectsApi.getChanges(projectId, 10),
    enabled: !e2eMocks && !!projectQuery.data,
  });

  const feedbackQuery = useQuery({
    queryKey: ["feedback", projectId],
    queryFn: () => projectsApi.getFeedback(projectId, "pending", 10),
    enabled: !e2eMocks && !!projectQuery.data,
  });

  const channelsQuery = useQuery({
    queryKey: ["project-channels", projectId],
    queryFn: () => channelsApi.list(projectId),
    enabled: !e2eMocks && !!projectQuery.data,
  });

  const project = e2eMocks ? e2eMocks.mockProjectDetail : projectQuery.data;
  const projectPending = e2eMocks ? false : projectQuery.isPending;
  const projectError = e2eMocks ? null : projectQuery.error;
  const metrics = e2eMocks ? e2eMocks.mockMetrics : metricsQuery.data;
  const changes = e2eMocks ? e2eMocks.mockChanges : changesQuery.data;
  const feedback = e2eMocks ? e2eMocks.mockFeedback : feedbackQuery.data;
  const channels = e2eMocks ? [] : channelsQuery.data;
  const isNewlyCreated = searchParams.get("setup") === "created";
  const hasChannels = Boolean(channels && channels.length > 0);

  const createPairingCode = useMutation({
    mutationFn: () => projectsApi.createKeeperPairingCode(projectId),
    onSuccess: (data) => {
      setPairingCode(data);
      setPairingError(null);
      setPairingCopyState("idle");
    },
    onError: (error) => {
      setPairingError(error instanceof Error ? error.message : "Failed to generate pairing code.");
    },
  });

  const scoutColumns = useMemo<DataTableColumn<ScoutInfo>[]>(() => [
    {
      key: "group",
      header: "Group",
      width: "w-[34%] min-w-[15rem]",
      renderCell: (scout) => (
        <DataCellText
          primary={scout.group_name}
          secondary={scout.role_description ?? scout.agent_id}
          primaryTruncate
          secondaryTruncate
        />
      ),
    },
    {
      key: "type",
      header: "Type",
      width: "w-[14%] min-w-[8rem]",
      renderCell: (scout) => <DataCellText primary={capitalize(scout.group_type)} secondary={scout.channel_id ?? "No channel"} />,
    },
    {
      key: "status",
      header: "Status",
      width: "w-[16%] min-w-[9rem]",
      renderCell: (scout) => <AgentStatusBadge status={scout.status} />,
    },
    {
      key: "skills",
      header: "Skills",
      width: "w-[36%] min-w-[14rem]",
      renderCell: (scout) => (
        <DataCellText
          primary={scout.installed_skills.length > 0 ? scout.installed_skills.join(", ") : "No skills installed"}
          secondary={scout.group_id}
          primaryTruncate
          secondaryTruncate
          secondaryMono
        />
      ),
    },
  ], []);

  const feedbackColumns = useMemo<DataTableColumn<FeedbackRecord>[]>(() => [
    {
      key: "content",
      header: "Feedback",
      width: "w-[52%] min-w-[18rem]",
      renderCell: (item) => (
        <DataCellText
          primary={item.raw_content}
          secondary={item.group_id}
          primaryTruncate
          secondaryTruncate
          secondaryMono
        />
      ),
    },
    {
      key: "severity",
      header: "Severity",
      width: "w-[16%] min-w-[8rem]",
      renderCell: (item) => <Chip tone={FEEDBACK_SEVERITY_TONE[item.severity]}>{FEEDBACK_SEVERITY_LABEL[item.severity]}</Chip>,
    },
    {
      key: "type",
      header: "Type",
      width: "w-[16%] min-w-[10rem]",
      renderCell: (item) => <DataCellText primary={item.feedback_type.replace("_", " ")} secondary={item.status} />,
    },
    {
      key: "created",
      header: "Created",
      width: "w-[16%] min-w-[10rem]",
      renderCell: (item) => <DataCellText primary={formatDateTime(item.created_at)} secondary={item.project_id} secondaryMono />,
    },
  ], []);

  if (projectPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">Loading project...</div>
      </div>
    );
  }

  if (projectError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-center">
          <div className="mb-2 text-[var(--danger-primary)]">Project not found or access denied.</div>
          <ActionLink href="/projects">Back to Projects</ActionLink>
        </div>
      </div>
    );
  }

  const pairingCommand = pairingCode ? `pair ${pairingCode.code}` : "";

  async function copyPairingCommand() {
    if (!pairingCommand) {
      return;
    }

    try {
      await navigator.clipboard.writeText(pairingCommand);
      setPairingCopyState("copied");
      window.setTimeout(() => {
        setPairingCopyState((current) => (current === "copied" ? "idle" : current));
      }, 2000);
    } catch {
      setPairingCopyState("error");
    }
  }

  return (
    <ProjectWorkspaceShell
      project={project}
      title={project.project_name}
      subtitle="Operate Keeper, Scouts, prompt review, and project setup from one focused workspace."
      actions={(
        <>
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="accent">Open Local Chat</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">Open Feishu Settings</ActionLink>
        </>
      )}
    >
      {isNewlyCreated ? <ProjectCreatedNotice projectId={projectId} /> : null}

      <ProjectSetupChecklist projectId={projectId} hasChannels={hasChannels} />

      {!hasChannels ? <ChannelSetupBanner projectId={projectId} /> : null}

      <Surface id="keeper-pairing" tone="tint" className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">Keeper Pairing For Feishu</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Local Chat already works without pairing. Use this optional step only when you want to talk to the dedicated Keeper Feishu bot.
            </p>
            <p className="mt-2 text-xs text-[var(--text-tertiary)]">
              This pairs your Feishu account with this project&apos;s Keeper bot. It is different from the platform invite code used with GatewayBot.
            </p>
          </div>
          <Button onClick={() => createPairingCode.mutate()} disabled={createPairingCode.isPending}>
            {createPairingCode.isPending ? "Generating..." : "Generate Pairing Code"}
          </Button>
        </div>

        {pairingError ? (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {pairingError}
          </div>
        ) : null}

        {pairingCode ? (
          <div className="rounded-[1.25rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0 flex-1">
                <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  Send This Exact Message
                </div>
                <div className="mt-2 rounded-[1rem] bg-[var(--text-primary)] px-4 py-3 font-mono text-xl font-semibold text-white">
                  {pairingCommand}
                </div>
                <div className="mt-2 text-sm text-[var(--text-secondary)]">
                  Do not send only the code. Keeper expects the full <span className="font-mono">pair ...</span> command.
                </div>
              </div>
              <Button variant={pairingCopyState === "copied" ? "secondary" : "primary"} onClick={() => void copyPairingCommand()}>
                {pairingCopyState === "copied" ? "Copied" : "Copy Command"}
              </Button>
            </div>
            <div className="mt-3 text-sm text-[var(--text-secondary)]">
              {pairingCopyState === "copied" ? "Pairing command copied." : null}
              {pairingCopyState === "error" ? "Failed to copy. Please copy the full command manually." : null}
            </div>
            <div className="mt-4 text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Raw One-Time Code</div>
            <div className="mt-1 font-mono text-lg font-semibold tracking-[0.2em] text-[var(--text-primary)]">
              {pairingCode.code}
            </div>
            <div className="mt-2 text-sm text-[var(--text-secondary)]">
              Expires at {formatDateTime(pairingCode.expires_at)}
            </div>
          </div>
        ) : null}
      </Surface>

      <section className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <Surface className="space-y-4">
          <SectionHeading
            title="Agents"
            description="Keeper, Scouts, and other loaded agents for this workspace."
          />
          {project.agents.length === 0 ? (
            <EmptyState title="No agents running" description="The workspace has not loaded any agents yet." />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {project.agents.map((agent) => (
                <AgentCard key={agent.agent_id} agent={agent} />
              ))}
            </div>
          )}
        </Surface>

        <Surface className="space-y-4">
          <div className="flex items-center justify-between gap-3">
            <SectionHeading
              title="Negative Trend"
              description="Track recent negative-signal volume for the current project."
            />
            <TrendRangeSelector value={metricDays} onChange={setMetricDays} />
          </div>
          <TrendChart data={metrics?.data_points ?? []} title="" height={280} />
        </Surface>
      </section>

      <Surface className="space-y-4">
        <SectionHeading
          title="Scouts"
          description="Monitor active group coverage, role descriptions, and installed skills."
        />
        {project.scouts.length === 0 ? (
          <EmptyState
            title="No Scouts yet"
            description="Ask Keeper to create a Scout for the group you want covered."
          />
        ) : (
          <DataTable
            ariaLabel="Project scouts"
            columns={scoutColumns}
            rows={project.scouts}
            getRowKey={(scout) => scout.agent_id}
          />
        )}
      </Surface>

      <section className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <Surface className="space-y-4">
          <div className="flex items-start justify-between gap-3">
            <SectionHeading
              title="Recent Changes"
              description="Review the latest project-scoped configuration and remediation activity."
            />
            {changes && changes.length > 0 ? <Chip tone="neutral">{changes.length} recent</Chip> : null}
          </div>
          {!changes || changes.length === 0 ? (
            <EmptyState title="No recent changes" description="New reviewable changes will appear here automatically." />
          ) : (
            <div className="space-y-2">
              {changes.map((change) => (
                <ChangeDiff key={change.change_id} change={change} />
              ))}
            </div>
          )}
        </Surface>

        <Surface className="space-y-4">
          <div className="flex items-start justify-between gap-3">
            <SectionHeading
              title="Pending Feedback"
              description="Incoming issues that still need triage or follow-up."
            />
            {feedback && feedback.length > 0 ? <Chip tone="warning">{feedback.length} pending</Chip> : null}
          </div>
          {!feedback || feedback.length === 0 ? (
            <EmptyState title="No pending feedback items" description="New pending feedback will surface here when customer signals arrive." />
          ) : (
            <DataTable
              ariaLabel="Pending feedback"
              columns={feedbackColumns}
              rows={feedback}
              getRowKey={(item) => item.feedback_id}
            />
          )}
        </Surface>
      </section>
    </ProjectWorkspaceShell>
  );
}

function SectionHeading({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div>
      <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
      <p className="mt-1 text-sm text-[var(--text-secondary)]">{description}</p>
    </div>
  );
}

function ChannelSetupBanner({ projectId }: { projectId: string }) {
  return (
    <Surface padding="compact" className="border-amber-200 bg-amber-50 shadow-none">
      <div className="flex flex-wrap items-center justify-between gap-4 text-sm text-amber-800">
        <span>
          <strong>Feishu bot access is not configured yet.</strong> That is fine for Local Chat. Add the App ID and App Secret later when you want real external Keeper and Scout traffic.
        </span>
        <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="border-amber-300 bg-white text-amber-800">
          Open Feishu Settings
        </ActionLink>
      </div>
    </Surface>
  );
}

function ProjectCreatedNotice({ projectId }: { projectId: string }) {
  return (
    <Surface padding="compact" className="border-emerald-200 bg-emerald-50 shadow-none">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-emerald-900">Project created</h2>
          <p className="mt-1 text-sm text-emerald-800">
            Start with Local Chat to run the first Keeper plus Scout loop in the dashboard. Feishu can wait until you need external messaging.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="accent">Open Local Chat</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">Configure Feishu Later</ActionLink>
        </div>
      </div>
    </Surface>
  );
}

function ProjectSetupChecklist({
  projectId,
  hasChannels,
}: {
  projectId: string;
  hasChannels: boolean;
}) {
  return (
    <Surface className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Recommended setup order</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            For public preview, start in Local Chat first. Use Feishu later as an optional baseline integration for real external messaging.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">Open Local Chat</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">Open Settings</ActionLink>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <SetupStepCard
          step="1"
          title="Open Local Chat"
          description="Send the first dashboard-native message to Keeper without any external IM credentials."
          actionLabel="Open Local Chat"
          href={`/projects/${projectId}/local-chat`}
          tone="active"
        />
        <SetupStepCard
          step="2"
          title="Create a Scout room"
          description="Use Local Chat room actors like Alice, Bob, or Operator to drive one Scout collaboration loop."
          actionLabel="Open Local Chat"
          href={`/projects/${projectId}/local-chat`}
          tone="active"
          statusText="No external account setup required"
        />
        <SetupStepCard
          step="3"
          title="Add Feishu only when needed"
          description="Configure App ID, App Secret, and Keeper pairing later when you want production-style external messaging."
          actionLabel="Open Feishu Settings"
          href={`/projects/${projectId}/settings`}
          tone={hasChannels ? "complete" : "upcoming"}
          statusText={hasChannels ? "External channel configured" : "Optional for dashboard-only evaluation"}
        />
      </div>
    </Surface>
  );
}

function SetupStepCard({
  step,
  title,
  description,
  href,
  actionLabel,
  tone,
  statusText,
}: {
  step: string;
  title: string;
  description: string;
  href?: string;
  actionLabel?: string;
  tone: "active" | "complete" | "upcoming";
  statusText?: string;
}) {
  const cardClassName = {
    active: "border-sky-200 bg-sky-50",
    complete: "border-emerald-200 bg-emerald-50",
    upcoming: "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)]",
  };
  const badgeClassName = {
    active: "bg-sky-600 text-white",
    complete: "bg-emerald-600 text-white",
    upcoming: "bg-[var(--text-primary)] text-white",
  };

  return (
    <Surface padding="compact" className={`${cardClassName[tone]} shadow-none`}>
      <div className={`flex h-8 w-8 items-center justify-center rounded-full text-sm font-semibold ${badgeClassName[tone]}`}>
        {step}
      </div>
      <h3 className="mt-4 text-sm font-semibold text-[var(--text-primary)]">{title}</h3>
      <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
      {statusText ? <p className="mt-3 text-xs font-medium uppercase tracking-[0.16em] text-[var(--text-tertiary)]">{statusText}</p> : null}
      {href && actionLabel ? (
        <ActionLink href={href} variant="subtle" className="mt-4 w-fit">
          {actionLabel}
        </ActionLink>
      ) : null}
    </Surface>
  );
}

function formatDateTime(value: string) {
  return new Date(value).toLocaleString();
}

function capitalize(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}
