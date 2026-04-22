"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams, useSearchParams } from "next/navigation";
import { AgentStatusBadge } from "@/components/agent-status";
import { ChangeDiff } from "@/components/change-diff";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { SearchField } from "@/components/ui/search-field";
import { Surface } from "@/components/ui/surface";
import { channelsApi, projectsApi } from "@/lib/api";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { useE2eMocks } from "@/lib/e2e-mocks";
import { getProjectSetupProgress, type ProjectSetupProgress, type ProjectSetupStepStatus } from "@/lib/project-setup-progress";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";
import { SampleProjectOverview } from "./sample-workspace-sections";
import type { AgentStatus, SignalRecord, InstalledSkillAssignmentInfo, KeeperPairingCodeInfo, ScoutInfo } from "@/types/api";

const FEEDBACK_SEVERITY_TONE: Record<SignalRecord["severity"], "danger" | "warning" | "neutral"> = {
  high: "danger",
  medium: "warning",
  low: "neutral",
};
const SKILL_PREVIEW_COUNT = 4;

export default function ProjectDetailPage() {
  const params = useParams();
  const searchParams = useSearchParams();
  const projectId = params.id as string;
  const { language, t } = useDashboardLanguage();
  const e2eMocks = useE2eMocks();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);
  const [pairingCode, setPairingCode] = useState<KeeperPairingCodeInfo | null>(null);
  const [pairingError, setPairingError] = useState<string | null>(null);
  const [pairingCopyState, setPairingCopyState] = useState<"idle" | "copied" | "error">("idle");
  const [selectedFeedbackId, setSelectedFeedbackId] = useState<string | null>(null);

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
    queryKey: ["signal", projectId],
    queryFn: () => projectsApi.getSignals(projectId, "pending", 10),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data,
  });

  const channelsQuery = useQuery({
    queryKey: ["project-channels", projectId],
    queryFn: () => channelsApi.list(projectId),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data,
  });

  const keeperSessionsQuery = useQuery({
    queryKey: ["project-sessions", projectId, "web_direct"],
    queryFn: () => projectsApi.listSessions(projectId, { source: "web_direct", limit: 20 }),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data,
  });

  const localChatRoomsQuery = useQuery({
    queryKey: ["project-local-chat-rooms", projectId],
    queryFn: () => projectsApi.listLocalChatRooms(projectId),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data,
  });

  const project = sampleWorkspace?.project ?? (e2eMocks ? e2eMocks.mockProjectDetail : projectQuery.data);
  const projectPending = e2eMocks ? false : projectQuery.isPending;
  const projectError = e2eMocks ? null : projectQuery.error;
  const changes = sampleWorkspace?.auditEntries ?? (e2eMocks ? e2eMocks.mockChanges : changesQuery.data);
  const feedback = sampleWorkspace ? [] : (e2eMocks ? e2eMocks.mockSignals : feedbackQuery.data);
  const channels = sampleWorkspace ? [] : (e2eMocks ? e2eMocks.mockChannels : channelsQuery.data ?? []);
  const keeperSessions = sampleWorkspace
    ? []
    : e2eMocks
      ? e2eMocks.mockProjectSessions.filter(
          (session) => session.project_id === projectId && session.agent_role === "keeper" && session.source === "web_direct",
        )
      : (keeperSessionsQuery.data ?? []).filter((session) => session.agent_role === "keeper");
  const localChatRooms = sampleWorkspace
    ? []
    : e2eMocks
      ? e2eMocks.mockLocalChatRooms.filter((room) => room.project_id === projectId)
      : localChatRoomsQuery.data ?? [];
  const isNewlyCreated = searchParams.get("setup") === "created";
  const createdFromSample = searchParams.get("source") === "sample";
  const setupProgress = getProjectSetupProgress({
    keeperSessionCount: keeperSessions.length,
    localRoomCount: localChatRooms.length,
    channelCount: channels.length,
    hasKeeperChannel: channels.some((channel) => channel.is_keeper),
  });
  const setupSteps = getProjectSetupStepViewModels(projectId, setupProgress, t);
  const [setupDetailsExpanded, setSetupDetailsExpanded] = useState(false);

  const createPairingCode = useMutation({
    mutationFn: () => projectsApi.createKeeperPairingCode(projectId),
    onSuccess: (data) => {
      setPairingCode(data);
      setPairingError(null);
      setPairingCopyState("idle");
    },
    onError: (error) => {
      setPairingError(error instanceof Error ? error.message : t("projectOverview.pairing.generateFailed"));
    },
  });

  const scoutColumns = useMemo<DataTableColumn<ScoutInfo>[]>(() => [
    {
      key: "group",
      header: t("projectOverview.scouts.table.group"),
      width: "w-[38%] min-w-[12rem]",
      renderCell: (scout) => <ScoutGroupCell scout={scout} />,
    },
    {
      key: "type",
      header: t("projectOverview.scouts.table.type"),
      width: "w-[14%] min-w-[7.25rem]",
      renderCell: (scout) => (
        <DataCellText
          primary={formatScoutGroupTypeLabel(scout.group_type, t)}
          secondary={scout.channel_id ?? t("projectOverview.scouts.noChannel")}
        />
      ),
    },
    {
      key: "status",
      header: t("projectOverview.shared.status"),
      width: "w-[14%] min-w-[7rem]",
      renderCell: (scout) => <AgentStatusBadge status={scout.status} />,
    },
    {
      key: "skills",
      header: t("projectOverview.scouts.table.skills"),
      width: "w-[34%] min-w-[11rem]",
      renderCell: (scout) => <ScoutSkillsCell scout={scout} />,
    },
  ], [t]);

  const activeFeedback = feedback?.find((item) => item.signal_id === selectedFeedbackId) ?? feedback?.[0] ?? null;

  const feedbackColumns: DataTableColumn<SignalRecord>[] = [
    {
      key: "content",
      header: t("projectOverview.reviewQueue.table.item"),
      width: "w-[40%] min-w-[15rem]",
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
      header: t("projectOverview.reviewQueue.table.severity"),
      width: "w-[14%] min-w-[8rem]",
      renderCell: (item) => (
        <Chip tone={FEEDBACK_SEVERITY_TONE[item.severity]}>{formatFeedbackSeverityLabel(item.severity, t)}</Chip>
      ),
    },
    {
      key: "type",
      header: t("projectOverview.reviewQueue.table.recordType"),
      width: "w-[14%] min-w-[10rem]",
      renderCell: (item) => (
        <DataCellText
          primary={item.signal_type.replace(/_/g, " ")}
          secondary={formatFeedbackStatusLabel(item.status, t)}
        />
      ),
    },
    {
      key: "created",
      header: t("projectOverview.reviewQueue.table.created"),
      width: "w-[14%] min-w-[10rem]",
      renderCell: (item) => (
        <DataCellText primary={formatDashboardDateTime(language, item.created_at)} secondary={item.project_id} secondaryMono />
      ),
    },
    {
      key: "actions",
      header: t("projectOverview.reviewQueue.table.actions"),
      width: "w-[18%] min-w-[9rem]",
      renderCell: (item) => (
        <ReviewQueueActionCell
          active={activeFeedback?.signal_id === item.signal_id}
          onReview={() => setSelectedFeedbackId(item.signal_id)}
        />
      ),
    },
  ];

  if (projectPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{t("projectOverview.page.loading")}</div>
      </div>
    );
  }

  if (projectError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-center">
          <div className="mb-2 text-[var(--danger-primary)]">{t("projectOverview.page.notFound")}</div>
          <ActionLink href="/projects">{t("projectOverview.page.backToProjects")}</ActionLink>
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
  const showSetupDetails = setupDetailsExpanded || isNewlyCreated || pairingCode != null || pairingError != null;
  const keeperSkillAssignments = getKeeperSkillAssignments(project);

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
      subtitle={t("projectOverview.page.subtitle")}
      actions={(
        <>
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="accent" className="flex-1 justify-center sm:flex-none">{t("projectOverview.setupChecklist.openLocalChat")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/usage`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("workspace.tabs.monitoring")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("projectOverview.setupChecklist.openSettings")}</ActionLink>
        </>
      )}
    >
      {isNewlyCreated ? <ProjectCreatedNotice projectId={projectId} createdFromSample={createdFromSample} /> : null}

      <ProjectSetupPanel
        projectId={projectId}
        setupProgress={setupProgress}
        setupSteps={setupSteps}
        showDetails={showSetupDetails}
        onToggleDetails={() => setSetupDetailsExpanded((current) => !current)}
        pairingCode={pairingCode}
        pairingCommand={pairingCommand}
        pairingError={pairingError}
        pairingCopyState={pairingCopyState}
        onGeneratePairing={() => createPairingCode.mutate()}
        generatingPairing={createPairingCode.isPending}
        onCopyPairing={() => void copyPairingCommand()}
      />

      <ProjectConsoleMap projectId={projectId} />

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
        <Surface className="min-w-0 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <SectionHeading
              title={t("projectOverview.recentChanges.title")}
              description={t("projectOverview.recentChanges.description")}
            />
            <div className="flex flex-wrap items-center gap-2">
              {changes && changes.length > 0 ? <Chip tone="neutral">{t("projectOverview.recentChanges.count", { count: changes.length })}</Chip> : null}
              <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">
                {t("projectOverview.reviewQueue.detail.openAudit")}
              </ActionLink>
            </div>
          </div>
          {!changes || changes.length === 0 ? (
            <EmptyState
              title={t("projectOverview.recentChanges.emptyTitle")}
              description={t("projectOverview.recentChanges.emptyDescription")}
              actions={<ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("projectOverview.reviewQueue.detail.openAudit")}</ActionLink>}
            />
          ) : (
            <div className="space-y-2">
              {changes.map((change) => (
                <ChangeDiff key={change.change_id} change={change} />
              ))}
            </div>
          )}
        </Surface>

        <Surface className="min-w-0 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <SectionHeading
              title={t("projectOverview.reviewQueue.title")}
              description={t("projectOverview.reviewQueue.description")}
            />
            <div className="flex flex-wrap items-center gap-2">
              {feedback && feedback.length > 0 ? <Chip tone="warning">{t("projectOverview.reviewQueue.count", { count: feedback.length })}</Chip> : null}
              <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">
                {t("projectOverview.reviewQueue.detail.openAudit")}
              </ActionLink>
            </div>
          </div>
          {!feedback || feedback.length === 0 ? (
            <EmptyState
              title={t("projectOverview.reviewQueue.emptyTitle")}
              description={t("projectOverview.reviewQueue.emptyDescription")}
              actions={(
                <>
                  <ActionLink href={`/projects/${projectId}/local-chat`} variant="accent">{t("projectOverview.setupChecklist.openLocalChat")}</ActionLink>
                  <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("projectOverview.reviewQueue.detail.openAudit")}</ActionLink>
                </>
              )}
            />
          ) : (
            <div className="space-y-4">
              <div className="md:hidden">
                <MobileReviewQueueList
                  items={feedback}
                  activeFeedbackId={activeFeedback?.signal_id ?? null}
                  onReview={(item) => setSelectedFeedbackId(item.signal_id)}
                />
              </div>
              <DataTable
                ariaLabel={t("projectOverview.reviewQueue.ariaLabel")}
                columns={feedbackColumns}
                rows={feedback}
                getRowKey={(item) => item.signal_id}
                className="hidden md:block"
              />
              {activeFeedback ? (
                <ReviewQueueDetailPanel
                  item={activeFeedback}
                  projectId={projectId}
                />
              ) : null}
            </div>
          )}
        </Surface>
      </section>

      <Surface className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <SectionHeading title={t("projectOverview.agents.title")} description={t("projectOverview.agents.description")} />
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone="neutral">{t("projectOverview.agents.count", { count: project.agents.length })}</Chip>
            <ActionLink href={`/projects/${projectId}/runs`} variant="subtle">{t("workspace.tabs.runs")}</ActionLink>
          </div>
        </div>
        {project.agents.length === 0 ? (
          <EmptyState
            title={t("projectOverview.agents.emptyTitle")}
            description={t("projectOverview.agents.emptyDescription")}
            actions={<ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">{t("projectOverview.setupChecklist.openLocalChat")}</ActionLink>}
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {project.agents.map((agent) => (
              <ProjectAgentCard
                key={agent.agent_id}
                agent={agent}
                installedSkillAssignments={agent.agent_type === "keeper" ? keeperSkillAssignments : undefined}
              />
            ))}
          </div>
        )}
      </Surface>

      <Surface className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <SectionHeading title={t("projectOverview.scouts.title")} description={t("projectOverview.scouts.description")} />
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone="neutral">{t("projectOverview.scouts.count", { count: project.scouts.length })}</Chip>
            <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">{t("projectOverview.setupChecklist.openSettings")}</ActionLink>
          </div>
        </div>
        {project.scouts.length === 0 ? (
          <EmptyState
            title={t("projectOverview.scouts.emptyTitle")}
            description={t("projectOverview.scouts.emptyDescription")}
            actions={<ActionLink href={`/projects/${projectId}/settings`} variant="subtle">{t("projectOverview.setupChecklist.openSettings")}</ActionLink>}
          />
        ) : (
          <>
            <div className="md:hidden">
              <MobileScoutsList scouts={project.scouts} />
            </div>
            <DataTable
              ariaLabel={t("projectOverview.scouts.ariaLabel")}
              columns={scoutColumns}
              rows={project.scouts}
              getRowKey={(scout) => scout.agent_id}
              className="hidden md:block"
            />
          </>
        )}
      </Surface>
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

function ProjectSetupPanel({
  projectId,
  setupProgress,
  setupSteps,
  showDetails,
  onToggleDetails,
  pairingCode,
  pairingCommand,
  pairingError,
  pairingCopyState,
  onGeneratePairing,
  generatingPairing,
  onCopyPairing,
}: {
  projectId: string;
  setupProgress: ProjectSetupProgress;
  setupSteps: ProjectSetupStepViewModel[];
  showDetails: boolean;
  onToggleDetails: () => void;
  pairingCode: KeeperPairingCodeInfo | null;
  pairingCommand: string;
  pairingError: string | null;
  pairingCopyState: "idle" | "copied" | "error";
  onGeneratePairing: () => void;
  generatingPairing: boolean;
  onCopyPairing: () => void;
}) {
  const { language, t } = useDashboardLanguage();
  const hasChannels = setupProgress.metrics.channelCount > 0;
  const canGeneratePairing = setupProgress.metrics.hasKeeperChannel;

  return (
    <Surface id="keeper-pairing" className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-3xl">
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectOverview.setupChecklist.title")}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">{t("projectOverview.setupChecklist.description")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">{t("projectOverview.setupChecklist.openLocalChat")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/usage`} variant="subtle">{t("workspace.tabs.monitoring")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">{t("projectOverview.setupChecklist.openSettings")}</ActionLink>
          <Button
            type="button"
            variant={canGeneratePairing ? "primary" : "secondary"}
            onClick={onGeneratePairing}
            disabled={generatingPairing || !canGeneratePairing}
          >
            {generatingPairing ? t("projectOverview.shared.generating") : t("projectOverview.pairing.generate")}
          </Button>
          <Button type="button" variant="ghost" onClick={onToggleDetails}>
            {showDetails ? t("projectOverview.setupChecklist.hideDetails") : t("projectOverview.setupChecklist.showDetails")}
          </Button>
        </div>
      </div>

      {!hasChannels ? (
        <div className="rounded-[1rem] border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <strong>{t("projectOverview.channelBanner.title")}</strong> {t("projectOverview.channelBanner.description")}
        </div>
      ) : null}

      <div className="grid gap-3 md:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
        <Surface tone="muted" padding="compact" className="space-y-3 shadow-none">
          <div className="space-y-2">
            {setupSteps.map((step) => (
              <div
                key={step.id}
                className="flex items-start justify-between gap-3 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3"
              >
                <div className="min-w-0">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{step.step}</p>
                  <p className="mt-1 text-sm font-semibold text-[var(--text-primary)]">{step.title}</p>
                  <p className="mt-1 text-xs text-[var(--text-secondary)]">{step.summary}</p>
                </div>
                <Chip tone={getSetupChipTone(step.status)}>{t(`projectOverview.setupChecklist.status.${step.status}` as const)}</Chip>
              </div>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            <Chip tone="neutral">{t("projectOverview.setupChecklist.metricsSessions", { count: setupProgress.metrics.keeperSessionCount })}</Chip>
            <Chip tone="neutral">{t("projectOverview.setupChecklist.metricsRooms", { count: setupProgress.metrics.localRoomCount })}</Chip>
            <Chip tone={hasChannels ? "info" : "neutral"}>
              {t("projectOverview.setupChecklist.metricsChannels", { count: setupProgress.metrics.channelCount })}
            </Chip>
            <Chip tone={canGeneratePairing ? "success" : "warning"}>
              {canGeneratePairing
                ? t("projectOverview.setupChecklist.keeperChannelReady")
                : t("projectOverview.setupChecklist.keeperChannelNeeded")}
            </Chip>
          </div>
          <div>
            <h3 className="text-sm font-semibold text-[var(--text-primary)]">{t("projectOverview.pairing.title")}</h3>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">{t("projectOverview.pairing.description")}</p>
            <p className="mt-2 text-xs text-[var(--text-tertiary)]">{t("projectOverview.pairing.helper")}</p>
          </div>
        </Surface>

        {pairingCode ? (
          <Surface tone="tint" padding="compact" className="space-y-3 shadow-none">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  {t("projectOverview.pairing.sendExactMessage")}
                </div>
                <div className="mt-2 rounded-[1rem] bg-[var(--text-primary)] px-4 py-3 font-mono text-base font-semibold text-white">
                  {pairingCommand}
                </div>
              </div>
              <Button
                type="button"
                variant={pairingCopyState === "copied" ? "secondary" : "primary"}
                onClick={onCopyPairing}
              >
                {pairingCopyState === "copied" ? t("projectOverview.shared.copied") : t("projectOverview.shared.copyCommand")}
              </Button>
            </div>
            <div className="text-sm text-[var(--text-secondary)]">
              {pairingCopyState === "copied" ? t("projectOverview.pairing.copied") : null}
              {pairingCopyState === "error" ? t("projectOverview.shared.copyFailed") : null}
            </div>
            <div className="text-sm text-[var(--text-secondary)]">
              {t("projectOverview.pairing.expiresAt", {
                time: formatDashboardDateTime(language, pairingCode.expires_at),
              })}
            </div>
          </Surface>
        ) : (
          <Surface tone="muted" padding="compact" className="space-y-3 shadow-none">
            {canGeneratePairing ? (
              <>
                <p className="text-sm text-[var(--text-secondary)]">
                  {t("projectOverview.pairing.sendFullCommandPrefix")} <span className="font-mono">pair ...</span> {t("projectOverview.pairing.sendFullCommandSuffix")}
                </p>
                <p className="text-xs text-[var(--text-tertiary)]">{t("projectOverview.pairing.rawCode")}</p>
              </>
            ) : (
              <>
                <p className="text-sm text-[var(--text-secondary)]">{t("projectOverview.pairing.requiresKeeperChannel")}</p>
                <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">
                  {t("projectOverview.setupChecklist.openSettings")}
                </ActionLink>
              </>
            )}
          </Surface>
        )}
      </div>

      {pairingError ? (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {pairingError}
        </div>
      ) : null}

      {showDetails ? (
        <div className="grid gap-4 md:grid-cols-3">
          {setupSteps.map((step) => (
            <SetupStepCard
              key={step.id}
              step={step.step}
              title={step.title}
              description={step.description}
              status={step.status}
              actionHref={step.actionHref}
              actionLabel={step.actionLabel}
            />
          ))}
        </div>
      ) : null}
    </Surface>
  );
}

export function ProjectConsoleMap({ projectId }: { projectId: string }) {
  const { t } = useDashboardLanguage();

  const sections = [
    {
      title: t("workspace.group.workflows"),
      description: t("projectOverview.consoleMap.workflowsDescription"),
      primaryLink: { href: `/projects/${projectId}/local-chat`, label: t("workspace.tabs.localChat") },
      secondaryLinks: [
        { href: `/projects/${projectId}/sessions`, label: t("workspace.tabs.sessions") },
      ],
    },
    {
      title: t("workspace.group.observe"),
      description: t("projectOverview.consoleMap.observeDescription"),
      primaryLink: { href: `/projects/${projectId}/usage`, label: t("workspace.tabs.monitoring") },
      secondaryLinks: [
        { href: `/projects/${projectId}/runs`, label: t("workspace.tabs.runs") },
        { href: `/audit?scope=project&projectId=${encodeURIComponent(projectId)}`, label: t("route.audit") },
      ],
    },
    {
      title: t("workspace.group.govern"),
      description: t("projectOverview.consoleMap.governDescription"),
      primaryLink: { href: `/projects/${projectId}/prompts`, label: t("workspace.tabs.prompts") },
      secondaryLinks: [
        { href: `/projects/${projectId}/dev-tasks`, label: t("workspace.tabs.devTasks") },
      ],
    },
    {
      title: t("workspace.group.configure"),
      description: t("projectOverview.consoleMap.configureDescription"),
      primaryLink: { href: `/projects/${projectId}/settings`, label: t("workspace.tabs.settings") },
      secondaryLinks: [
        { href: "#keeper-pairing", label: t("projectOverview.page.pairKeeper") },
      ],
    },
  ];

  return (
    <Surface tone="tint" className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectOverview.consoleMap.title")}</h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          {t("projectOverview.consoleMap.description")}
        </p>
      </div>
      <div className="grid gap-4 xl:grid-cols-4">
        {sections.map((section) => (
          <Surface key={section.title} tone="muted" padding="compact" className="space-y-3 shadow-none">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {section.title}
            </p>
            <div className="space-y-3">
              <p className="text-sm leading-6 text-[var(--text-secondary)]">
                {section.description}
              </p>
              <div className="flex flex-wrap gap-2">
                <ActionLink href={section.primaryLink.href} variant="accent">
                  {section.primaryLink.label}
                </ActionLink>
                {section.secondaryLinks.map((link) => (
                  <ActionLink key={link.href} href={link.href} variant="subtle">
                    {link.label}
                  </ActionLink>
                ))}
              </div>
            </div>
          </Surface>
        ))}
      </div>
    </Surface>
  );
}

function SetupStepCard({
  step,
  title,
  description,
  status,
  actionHref,
  actionLabel,
}: {
  step: string;
  title: string;
  description: string;
  status: ProjectSetupStepStatus;
  actionHref: string;
  actionLabel: string;
}) {
  const { t } = useDashboardLanguage();
  const cardClassName = {
    complete: "border-emerald-200 bg-emerald-50",
    ready: "border-sky-200 bg-sky-50",
    action: "border-amber-200 bg-amber-50",
    upcoming: "border-slate-200 bg-white",
  };
  const labelClassName = {
    complete: "text-emerald-800",
    ready: "text-sky-800",
    action: "text-amber-800",
    upcoming: "text-slate-700",
  };

  return (
    <Surface padding="compact" className={`${cardClassName[status]} space-y-3 shadow-none`}>
      <div className="flex items-start justify-between gap-3">
        <p className={`text-[11px] font-semibold uppercase tracking-[0.18em] ${labelClassName[status]}`}>{step}</p>
        <Chip tone={getSetupChipTone(status)}>{t(`projectOverview.setupChecklist.status.${status}` as const)}</Chip>
      </div>
      <h3 className="text-[0.94rem] font-semibold text-[var(--text-primary)]">{title}</h3>
      <p className="text-[0.82rem] leading-5 text-[var(--text-secondary)]">{description}</p>
      <ActionLink href={actionHref} variant="subtle">
        {actionLabel}
      </ActionLink>
    </Surface>
  );
}

type ProjectSetupStepViewModel = {
  id: "localValidation" | "scoutCoverage" | "connectedMessaging";
  step: string;
  title: string;
  summary: string;
  description: string;
  status: ProjectSetupStepStatus;
  actionHref: string;
  actionLabel: string;
};

function getProjectSetupStepViewModels(
  projectId: string,
  setupProgress: ProjectSetupProgress,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): ProjectSetupStepViewModel[] {
  const { metrics, steps } = setupProgress;

  return [
    {
      id: "localValidation",
      step: t("projectOverview.setupChecklist.step1"),
      title: t("projectOverview.setupChecklist.step1Title"),
      summary:
        metrics.keeperSessionCount > 0
          ? t("projectOverview.setupChecklist.step1SummaryComplete", { count: metrics.keeperSessionCount })
          : t("projectOverview.setupChecklist.step1SummaryAction"),
      description:
        metrics.keeperSessionCount > 0
          ? t("projectOverview.setupChecklist.step1DescriptionComplete", { count: metrics.keeperSessionCount })
          : t("projectOverview.setupChecklist.step1DescriptionAction"),
      status: steps.localValidation.status,
      actionHref: `/projects/${projectId}/local-chat`,
      actionLabel: t("projectOverview.setupChecklist.step1Action"),
    },
    {
      id: "scoutCoverage",
      step: t("projectOverview.setupChecklist.step2"),
      title: t("projectOverview.setupChecklist.step2Title"),
      summary:
        metrics.localRoomCount > 0
          ? t("projectOverview.setupChecklist.step2SummaryComplete", { count: metrics.localRoomCount })
          : metrics.keeperSessionCount > 0
            ? t("projectOverview.setupChecklist.step2SummaryReady")
            : t("projectOverview.setupChecklist.step2SummaryUpcoming"),
      description:
        metrics.localRoomCount > 0
          ? t("projectOverview.setupChecklist.step2DescriptionComplete", { count: metrics.localRoomCount })
          : metrics.keeperSessionCount > 0
            ? t("projectOverview.setupChecklist.step2DescriptionReady")
            : t("projectOverview.setupChecklist.step2DescriptionUpcoming"),
      status: steps.scoutCoverage.status,
      actionHref: `/projects/${projectId}/local-chat`,
      actionLabel: t("projectOverview.setupChecklist.step2Action"),
    },
    {
      id: "connectedMessaging",
      step: t("projectOverview.setupChecklist.step3"),
      title: t("projectOverview.setupChecklist.step3Title"),
      summary:
        metrics.hasKeeperChannel
          ? t("projectOverview.setupChecklist.step3SummaryReady")
          : metrics.channelCount > 0
            ? t("projectOverview.setupChecklist.step3SummaryAction")
            : t("projectOverview.setupChecklist.step3SummaryUpcoming"),
      description:
        metrics.hasKeeperChannel
          ? t("projectOverview.setupChecklist.step3DescriptionReady", { count: metrics.channelCount })
          : metrics.channelCount > 0
            ? t("projectOverview.setupChecklist.step3DescriptionAction", { count: metrics.channelCount })
            : metrics.keeperSessionCount > 0 || metrics.localRoomCount > 0
              ? t("projectOverview.setupChecklist.step3DescriptionOptional")
              : t("projectOverview.setupChecklist.step3DescriptionUpcoming"),
      status: steps.connectedMessaging.status,
      actionHref: metrics.hasKeeperChannel ? "#keeper-pairing" : `/projects/${projectId}/settings`,
      actionLabel: metrics.hasKeeperChannel
        ? t("projectOverview.setupChecklist.step3ActionReady")
        : t("projectOverview.setupChecklist.step3Action"),
    },
  ];
}

function getSetupChipTone(status: ProjectSetupStepStatus): "success" | "info" | "warning" | "neutral" {
  switch (status) {
    case "complete":
      return "success";
    case "ready":
      return "info";
    case "action":
      return "warning";
    case "upcoming":
      return "neutral";
  }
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
  const { t } = useDashboardLanguage();
  const assignments = getScoutSkillAssignments(scout);

  return (
    <div className="min-w-0">
      {assignments.length > 0 ? (
        <InstalledSkillAssignmentsList assignments={assignments} />
      ) : (
        <p className="text-sm font-medium leading-5 text-[var(--text-primary)] [overflow-wrap:anywhere]">
          {t("projectOverview.scouts.noSkills")}
        </p>
      )}
      <p className="mt-1 break-all font-mono text-xs leading-5 text-[var(--text-secondary)]">
        {scout.group_id}
      </p>
    </div>
  );
}

export function ProjectAgentCard({
  agent,
  installedSkillAssignments,
}: {
  agent: AgentStatus;
  installedSkillAssignments?: InstalledSkillAssignmentInfo[];
}) {
  const { t } = useDashboardLanguage();
  const typeLabel = formatAgentTypeLabel(agent.agent_type, t);

  return (
    <Surface as="article" padding="compact" className="h-full">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {typeLabel}
          </div>
          <div className="mt-1 truncate font-mono text-sm text-[var(--text-primary)]">{agent.agent_id}</div>
        </div>
        <AgentStatusBadge status={agent.status} />
      </div>

      {installedSkillAssignments ? (
        <div className="mt-4 space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("projectOverview.scouts.table.skills")}
          </div>
          {installedSkillAssignments.length > 0 ? (
            <InstalledSkillAssignmentsList assignments={installedSkillAssignments} />
          ) : (
            <p className="text-sm font-medium leading-5 text-[var(--text-primary)] [overflow-wrap:anywhere]">
              {t("projectOverview.scouts.noSkills")}
            </p>
          )}
        </div>
      ) : null}

      {agent.error_message ? (
        <div role="alert" className="mt-3 rounded-2xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {agent.error_message}
        </div>
      ) : null}
    </Surface>
  );
}

function InstalledSkillAssignmentsList({
  assignments,
}: {
  assignments: InstalledSkillAssignmentInfo[];
}) {
  const { t } = useDashboardLanguage();
  const [expanded, setExpanded] = useState(false);
  const [query, setQuery] = useState("");
  const normalizedQuery = query.trim().toLowerCase();
  const builtinCount = assignments.filter((assignment) => assignment.source === "builtin").length;
  const projectLocalCount = assignments.length - builtinCount;
  const previewAssignments = assignments.slice(0, SKILL_PREVIEW_COUNT);
  const filteredAssignments = assignments.filter((assignment) => {
    if (!normalizedQuery) {
      return true;
    }
    const sourceLabel = formatSkillSourceLabel(assignment.source, t).toLowerCase();
    return assignment.name.toLowerCase().includes(normalizedQuery)
      || (assignment.version ?? "").toLowerCase().includes(normalizedQuery)
      || sourceLabel.includes(normalizedQuery);
  });

  if (assignments.length <= SKILL_PREVIEW_COUNT) {
    return (
      <div className="flex flex-wrap gap-2">
        {assignments.map((assignment) => (
          <SkillAssignmentBadge
            key={`${assignment.name}-${assignment.version}-${assignment.source}`}
            assignment={assignment}
          />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Chip tone="neutral">{t("projectOverview.skills.summaryCount", { count: assignments.length })}</Chip>
        {builtinCount > 0 ? (
          <Chip tone="neutral">{t("projectOverview.skills.builtinCount", { count: builtinCount })}</Chip>
        ) : null}
        {projectLocalCount > 0 ? (
          <Chip tone="info">{t("projectOverview.skills.projectLocalCount", { count: projectLocalCount })}</Chip>
        ) : null}
        <Button
          variant="ghost"
          size="sm"
          className="ml-auto"
          onClick={() => setExpanded((current) => !current)}
          aria-expanded={expanded}
        >
          {expanded
            ? t("projectOverview.skills.collapse")
            : t("projectOverview.skills.showAll", { count: assignments.length })}
        </Button>
      </div>

      <div className="flex flex-wrap gap-2">
        {previewAssignments.map((assignment) => (
          <SkillAssignmentBadge
            key={`${assignment.name}-${assignment.version}-${assignment.source}`}
            assignment={assignment}
          />
        ))}
        <Chip tone="neutral">+{assignments.length - previewAssignments.length}</Chip>
      </div>

      {expanded ? (
        <div className="space-y-3 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-3">
          <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
            <SearchField
              label={t("projectOverview.skills.filterLabel")}
              hideLabel
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={t("projectOverview.skills.filterPlaceholder")}
              containerClassName="w-full md:max-w-xs"
            />
            <p className="text-xs text-[var(--text-secondary)]">
              {t("projectOverview.skills.results", {
                visible: filteredAssignments.length,
                total: assignments.length,
              })}
            </p>
          </div>

          {filteredAssignments.length > 0 ? (
            <div className="max-h-56 overflow-y-auto pr-1">
              <div className="flex flex-wrap gap-2">
                {filteredAssignments.map((assignment) => (
                  <SkillAssignmentBadge
                    key={`${assignment.name}-${assignment.version}-${assignment.source}`}
                    assignment={assignment}
                  />
                ))}
              </div>
            </div>
          ) : (
            <p className="rounded-[0.9rem] border border-dashed border-[var(--border-subtle)] px-3 py-2 text-sm text-[var(--text-secondary)]">
              {t("projectOverview.skills.noMatches")}
            </p>
          )}
        </div>
      ) : null}
    </div>
  );
}

function SkillAssignmentBadge({
  assignment,
}: {
  assignment: InstalledSkillAssignmentInfo;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <Chip tone="accent" className="[overflow-wrap:anywhere]">
        {assignment.name} v{assignment.version}
      </Chip>
      <Chip tone={assignment.source === "project-local" ? "info" : "neutral"}>
        {formatSkillSourceLabel(assignment.source, t)}
      </Chip>
    </div>
  );
}

export function ReviewQueueActionCell({
  active,
  onReview,
}: {
  active: boolean;
  onReview: () => void;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div className="flex min-w-0 justify-start">
      <Button
        variant={active ? "primary" : "secondary"}
        size="sm"
        onClick={onReview}
      >
        {t("projectOverview.reviewQueue.actions.review")}
      </Button>
    </div>
  );
}

export function MobileReviewQueueList({
  items,
  activeFeedbackId,
  onReview,
}: {
  items: SignalRecord[];
  activeFeedbackId: string | null;
  onReview: (item: SignalRecord) => void;
}) {
  const { language, t } = useDashboardLanguage();

  return (
    <div className="space-y-3">
      {items.map((item) => {
        const active = activeFeedbackId === item.signal_id;

        return (
          <Surface
            key={item.signal_id}
            tone={active ? "tint" : "muted"}
            padding="compact"
            className="space-y-3 shadow-none"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]">
                  {item.raw_content}
                </p>
                <p className="mt-1 break-all font-mono text-xs text-[var(--text-secondary)]">
                  {item.group_id}
                </p>
              </div>
              <Chip tone={FEEDBACK_SEVERITY_TONE[item.severity]}>
                {formatFeedbackSeverityLabel(item.severity, t)}
              </Chip>
            </div>

            <div className="flex flex-wrap gap-2">
              <Chip tone="neutral">{item.signal_type.replace(/_/g, " ")}</Chip>
              <Chip tone="neutral">{formatFeedbackStatusLabel(item.status, t)}</Chip>
              <Chip tone="neutral">{formatDashboardDateTime(language, item.created_at)}</Chip>
            </div>

            <Button
              variant={active ? "primary" : "secondary"}
              size="sm"
              onClick={() => onReview(item)}
            >
              {t("projectOverview.reviewQueue.actions.review")}
            </Button>
          </Surface>
        );
      })}
    </div>
  );
}

export function ReviewQueueDetailPanel({
  item,
  projectId,
}: {
  item: SignalRecord;
  projectId: string;
}) {
  const { language, t } = useDashboardLanguage();

  return (
    <Surface id="review-queue-detail" tone="muted" padding="compact" className="space-y-4 shadow-none">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-3xl">
          <h3 className="text-base font-semibold text-[var(--text-primary)]">
            {t("projectOverview.reviewQueue.detail.title")}
          </h3>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t("projectOverview.reviewQueue.detail.description")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle">
            {t("projectOverview.reviewQueue.detail.openSessions")}
          </ActionLink>
          <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">
            {t("projectOverview.reviewQueue.detail.openAudit")}
          </ActionLink>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Chip tone={FEEDBACK_SEVERITY_TONE[item.severity]}>{formatFeedbackSeverityLabel(item.severity, t)}</Chip>
        <Chip tone="neutral">{formatFeedbackStatusLabel(item.status, t)}</Chip>
        <Chip tone="accent">{item.signal_type.replace(/_/g, " ")}</Chip>
      </div>

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.group")}
          value={item.group_id}
          mono
          breakAll
        />
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.created")}
          value={formatDashboardDateTime(language, item.created_at)}
        />
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.status")}
          value={formatFeedbackStatusLabel(item.status, t)}
        />
      </div>

      <div className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
          {t("projectOverview.reviewQueue.detail.fullContent")}
        </p>
        <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
          <p className="whitespace-pre-wrap break-words text-sm leading-6 text-[var(--text-primary)]">
            {item.raw_content}
          </p>
        </div>
      </div>
    </Surface>
  );
}

export function MobileScoutsList({ scouts }: { scouts: ScoutInfo[] }) {
  const { t } = useDashboardLanguage();

  return (
    <div className="space-y-3">
      {scouts.map((scout) => {
        const assignments = getScoutSkillAssignments(scout);

        return (
          <Surface key={scout.agent_id} tone="muted" padding="compact" className="space-y-3 shadow-none">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]">
                  {scout.group_name}
                </p>
                <p className="mt-1 text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
                  {scout.role_description ?? scout.agent_id}
                </p>
              </div>
              <AgentStatusBadge status={scout.status} />
            </div>

            <div className="flex flex-wrap gap-2">
              <Chip tone="neutral">{formatScoutGroupTypeLabel(scout.group_type, t)}</Chip>
              <Chip tone="neutral">{scout.channel_id ?? t("projectOverview.scouts.noChannel")}</Chip>
            </div>

            {assignments.length > 0 ? (
              <InstalledSkillAssignmentsList assignments={assignments} />
            ) : (
              <p className="text-sm text-[var(--text-secondary)]">{t("projectOverview.scouts.noSkills")}</p>
            )}

            <div className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("projectOverview.scouts.table.group")}
              </p>
              <p className="mt-1 break-all font-mono text-xs text-[var(--text-secondary)]">
                {scout.group_id}
              </p>
            </div>
          </Surface>
        );
      })}
    </div>
  );
}

function DetailCard({
  label,
  value,
  mono = false,
  breakAll = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
  breakAll?: boolean;
}) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</p>
      <p className={`mt-2 text-sm text-[var(--text-primary)] ${mono ? "font-mono" : ""} ${breakAll ? "break-all" : "[overflow-wrap:anywhere]"}`}>
        {value}
      </p>
    </div>
  );
}

function formatFeedbackSeverityLabel(
  severity: SignalRecord["severity"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels = {
    high: t("projectOverview.reviewQueue.severity.high"),
    medium: t("projectOverview.reviewQueue.severity.medium"),
    low: t("projectOverview.reviewQueue.severity.low"),
  } as const;
  return labels[severity];
}

function formatFeedbackStatusLabel(
  status: SignalRecord["status"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<SignalRecord["status"], string> = {
    pending: t("projectCommon.signalStatus.pending"),
    processed: t("projectCommon.signalStatus.processed"),
    ignored: t("projectCommon.signalStatus.ignored"),
  };
  return labels[status];
}

function formatScoutGroupTypeLabel(
  value: ScoutInfo["group_type"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<string, string> = {
    internal: t("projectOverview.scouts.groupType.internal"),
    internal_team: t("projectOverview.scouts.groupType.internalTeam"),
    client: t("projectOverview.scouts.groupType.client"),
  };
  return labels[value] ?? capitalize(value);
}

function capitalize(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function formatSkillSourceLabel(
  source: InstalledSkillAssignmentInfo["source"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  return source === "project-local"
    ? t("projectSettings.skills.source.project-local")
    : t("projectSettings.skills.source.builtin");
}

function formatAgentTypeLabel(
  agentType: AgentStatus["agent_type"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<AgentStatus["agent_type"], string> = {
    keeper: t("projectCommon.agentType.keeper"),
    scout: t("projectCommon.agentType.scout"),
  };
  return labels[agentType];
}

function getKeeperSkillAssignments(
  project: {
    keeper_skill_assignments?: InstalledSkillAssignmentInfo[];
    keeper_installed_skills?: string[];
  } | null | undefined,
): InstalledSkillAssignmentInfo[] {
  if (!project) {
    return [];
  }
  if (project.keeper_skill_assignments && project.keeper_skill_assignments.length > 0) {
    return project.keeper_skill_assignments;
  }
  return (project.keeper_installed_skills ?? []).map((name) => ({
    name,
    version: "latest",
    source: "builtin",
  }));
}

function getScoutSkillAssignments(scout: ScoutInfo): InstalledSkillAssignmentInfo[] {
  if (scout.installed_skill_assignments && scout.installed_skill_assignments.length > 0) {
    return scout.installed_skill_assignments;
  }
  return scout.installed_skills.map((name) => ({
    name,
    version: "latest",
    source: "builtin",
  }));
}
