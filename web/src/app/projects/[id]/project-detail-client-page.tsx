"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams, useSearchParams } from "next/navigation";
import { channelsApi, projectsApi } from "@/lib/api";
import { AgentCard, AgentStatusBadge } from "@/components/agent-status";
import { ChangeDiff } from "@/components/change-diff";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { useE2eMocks } from "@/lib/e2e-mocks";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Surface } from "@/components/ui/surface";
import { SampleProjectOverview } from "./sample-workspace-sections";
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
  const { language } = useDashboardLanguage();
  const e2eMocks = useE2eMocks();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);
  const [pairingCode, setPairingCode] = useState<KeeperPairingCodeInfo | null>(null);
  const [pairingError, setPairingError] = useState<string | null>(null);
  const [pairingCopyState, setPairingCopyState] = useState<"idle" | "copied" | "error">("idle");

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: !e2eMocks && !sampleWorkspace,
    refetchInterval: 30_000,
  });

  const changesQuery = useQuery({
    queryKey: ["changes", projectId],
    queryFn: () => projectsApi.getChanges(projectId, 10),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data,
  });

  const feedbackQuery = useQuery({
    queryKey: ["feedback", projectId],
    queryFn: () => projectsApi.getFeedback(projectId, "pending", 10),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data,
  });

  const channelsQuery = useQuery({
    queryKey: ["project-channels", projectId],
    queryFn: () => channelsApi.list(projectId),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data,
  });

  const project = sampleWorkspace?.project ?? (e2eMocks ? e2eMocks.mockProjectDetail : projectQuery.data);
  const projectPending = e2eMocks ? false : projectQuery.isPending;
  const projectError = e2eMocks ? null : projectQuery.error;
  const changes = sampleWorkspace?.auditEntries ?? (e2eMocks ? e2eMocks.mockChanges : changesQuery.data);
  const feedback = sampleWorkspace ? [] : (e2eMocks ? e2eMocks.mockFeedback : feedbackQuery.data);
  const channels = sampleWorkspace ? [] : (e2eMocks ? [] : channelsQuery.data);
  const isNewlyCreated = searchParams.get("setup") === "created";
  const createdFromSample = searchParams.get("source") === "sample";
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
      width: "w-[38%] min-w-[12rem]",
      renderCell: (scout) => <ScoutGroupCell scout={scout} />,
    },
    {
      key: "type",
      header: "Type",
      width: "w-[14%] min-w-[7.25rem]",
      renderCell: (scout) => <DataCellText primary={capitalize(scout.group_type)} secondary={scout.channel_id ?? "No channel"} />,
    },
    {
      key: "status",
      header: "Status",
      width: "w-[14%] min-w-[7rem]",
      renderCell: (scout) => <AgentStatusBadge status={scout.status} />,
    },
    {
      key: "skills",
      header: "Skills",
      width: "w-[34%] min-w-[11rem]",
      renderCell: (scout) => <ScoutSkillsCell scout={scout} />,
    },
  ], []);

  const feedbackColumns = useMemo<DataTableColumn<FeedbackRecord>[]>(() => [
    {
      key: "content",
      header: "Item",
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
      header: "Record type",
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

  if (sampleWorkspace) {
    return (
      <SampleProjectOverview
        projectId={projectId}
        sampleWorkspace={sampleWorkspace}
        language={language}
      />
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
      projectId={projectId}
      title={project.project_name}
      subtitle="Review setup status, pairing, recent activity, prompt changes, settings, and usage for this project."
      actions={(
        <>
          <ActionLink href="#keeper-pairing" variant="subtle">Pair Keeper</ActionLink>
          <ActionLink href={`/projects/${projectId}/prompts`} variant="accent">Prompt Review</ActionLink>
        </>
      )}
    >
      {isNewlyCreated ? <ProjectCreatedNotice projectId={projectId} createdFromSample={createdFromSample} /> : null}

      <ProjectSetupChecklist projectId={projectId} hasChannels={hasChannels} />

      {!hasChannels ? <ChannelSetupBanner projectId={projectId} /> : null}

      <Surface id="keeper-pairing" tone="tint" className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">Keeper pairing</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Use pairing when this project needs direct Keeper access through a connected channel. Local Chat remains available without it.
            </p>
            <p className="mt-2 text-xs text-[var(--text-tertiary)]">
              This links your account to this project&apos;s Keeper bot. It is separate from platform-level account activation.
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

      <Surface className="space-y-4">
        <SectionHeading
          title="Agents"
          description="Keeper, Scouts, and other active agents currently loaded for this project."
        />
        {project.agents.length === 0 ? (
          <EmptyState title="No agents running" description="No agents are active for this project yet." />
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {project.agents.map((agent) => (
              <AgentCard key={agent.agent_id} agent={agent} />
            ))}
          </div>
        )}
      </Surface>

      <Surface className="space-y-4">
        <SectionHeading
          title="Scouts"
          description="Monitor active group coverage, role descriptions, and installed skills."
        />
        {project.scouts.length === 0 ? (
          <EmptyState
            title="No Scouts yet"
            description="Create a Scout when this project needs additional group coverage."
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
              description="Review the latest project-level configuration and operational activity."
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
              title="Review queue"
              description="Open items that still need operator review or a next action."
            />
            {feedback && feedback.length > 0 ? <Chip tone="warning">{feedback.length} open</Chip> : null}
          </div>
          {!feedback || feedback.length === 0 ? (
            <EmptyState title="No open review items" description="New review items will appear here automatically." />
          ) : (
            <DataTable
              ariaLabel="Review queue"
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
          <strong>Channel access is not configured yet.</strong> Continue in Local Chat, or add project channels when connected messaging is needed.
        </span>
        <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="border-amber-300 bg-white text-amber-800">
          Open settings
        </ActionLink>
      </div>
    </Surface>
  );
}

function ProjectCreatedNotice({
  projectId,
  createdFromSample,
}: {
  projectId: string;
  createdFromSample: boolean;
}) {
  const { t } = useDashboardLanguage();

  return (
    <Surface padding="compact" className="border-emerald-200 bg-emerald-50 shadow-none">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-emerald-900">
            {createdFromSample ? t("projects.sampleCreatedTitle") : t("projects.createdTitle")}
          </h2>
          <p className="mt-1 text-sm text-emerald-800">
            {createdFromSample ? t("projects.sampleCreatedDescription") : t("projects.createdDescription")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="accent">{t("projects.createdLocalChat")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">{t("projects.createdSettings")}</ActionLink>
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
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Setup checklist</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Move from local validation to connected messaging in the order below.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">Open Local Chat</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">Open Settings</ActionLink>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <SetupStepCard
          step="1. Local validation"
          title="Open Local Chat"
          description="Send the first message to Keeper and confirm the core project setup."
          tone="active"
          statusText="Start here"
        />
        <SetupStepCard
          step="2. Scout coverage"
          title="Create a Scout room"
          description="Create a room, post sample activity, and verify Scout coverage."
          tone="active"
          statusText="Local validation"
        />
        <SetupStepCard
          step="3. External channels"
          title="Configure project channels"
          description="Add channel credentials and complete Keeper pairing when connected messaging is required."
          tone={hasChannels ? "complete" : "upcoming"}
          statusText={hasChannels ? "Channel configured" : "Optional until needed"}
        />
      </div>
    </Surface>
  );
}

function SetupStepCard({
  step,
  title,
  description,
  tone,
  statusText,
}: {
  step: string;
  title: string;
  description: string;
  tone: "active" | "complete" | "upcoming";
  statusText?: string;
}) {
  const cardClassName = {
    active: "border-[#d6e1ef] bg-[#f5f8fc]",
    complete: "border-[#d7e8dd] bg-[#f5faf7]",
    upcoming: "border-[#eadfcf] bg-[#fdf8f0]",
  };
  const labelClassName = {
    active: "text-[#3a6f95]",
    complete: "text-[#337153]",
    upcoming: "text-[#8b6a32]",
  };

  return (
    <Surface padding="compact" className={`${cardClassName[tone]} space-y-2 shadow-none`}>
      <p className={`text-[11px] font-semibold uppercase tracking-[0.18em] ${labelClassName[tone]}`}>{step}</p>
      <h3 className="text-[0.94rem] font-semibold text-[var(--text-primary)]">{title}</h3>
      <p className="text-[0.82rem] leading-5 text-[var(--text-secondary)]">{description}</p>
      {statusText ? <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{statusText}</p> : null}
    </Surface>
  );
}

export function ScoutGroupCell({ scout }: { scout: ScoutInfo }) {
  return (
    <div className="min-w-0">
      <p className="text-sm font-medium leading-5 text-[var(--text-primary)] [overflow-wrap:anywhere]">
        {scout.group_name}
      </p>
      <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)] [overflow-wrap:anywhere]">
        {scout.role_description ?? scout.agent_id}
      </p>
    </div>
  );
}

export function ScoutSkillsCell({ scout }: { scout: ScoutInfo }) {
  return (
    <div className="min-w-0">
      <p className="text-sm font-medium leading-5 text-[var(--text-primary)] [overflow-wrap:anywhere]">
        {scout.installed_skills.length > 0 ? scout.installed_skills.join(", ") : "No skills installed"}
      </p>
      <p className="mt-1 break-all font-mono text-xs leading-5 text-[var(--text-secondary)]">
        {scout.group_id}
      </p>
    </div>
  );
}

function formatDateTime(value: string) {
  return new Date(value).toLocaleString();
}

function capitalize(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}
