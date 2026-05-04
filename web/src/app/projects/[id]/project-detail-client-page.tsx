"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, useSearchParams } from "next/navigation";
import { AgentStatusBadge } from "@/components/agent-status";
import { ChangeDiff } from "@/components/change-diff";
import { parseOperationalActionMetadata } from "@/components/operational-action-card";
import { ProjectReadOnlyBanner } from "@/components/project-read-only-banner";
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
import type {
  AgentStatus,
  ChangeRecord,
  ChangeDecisionResult,
  ChangeRecordPage,
  InstalledSkillAssignmentInfo,
  KeeperPairingCodeInfo,
  PostRunReviewCandidate,
  PostRunReviewDecisionResult,
  ScoutInfo,
  SkillEvolutionCandidate,
  SkillEvolutionDecisionResult,
} from "@/types/api";

const SKILL_PREVIEW_COUNT = 4;

type ReviewQueueCandidate = PostRunReviewCandidate | SkillEvolutionCandidate;
type ReviewQueueActionResult = PostRunReviewDecisionResult | SkillEvolutionDecisionResult;

export function partitionReviewCandidates<T extends ReviewQueueCandidate>(items: T[]) {
  return {
    actionable: items.filter((item) => item.candidate_type !== "continuity_note"),
    continuity: items.filter((item) => item.candidate_type === "continuity_note"),
  };
}

function createReviewQueueColumns({
  language,
  t,
  activeCandidateId,
  onReview,
}: {
  language: ReturnType<typeof useDashboardLanguage>["language"];
  t: ReturnType<typeof useDashboardLanguage>["t"];
  activeCandidateId: string | null;
  onReview: (candidateId: string) => void;
}): DataTableColumn<ReviewQueueCandidate>[] {
  return [
    {
      key: "summary",
      header: t("projectOverview.reviewQueue.table.item"),
      width: "w-[34%] min-w-[15rem]",
      renderCell: (item) => (
        <DataCellText
          primary={item.summary}
          secondary={item.target_surface}
          primaryTruncate
          secondaryTruncate
        />
      ),
    },
    {
      key: "type",
      header: t("projectOverview.reviewQueue.table.recordType"),
      width: "w-[18%] min-w-[11rem]",
      renderCell: (item) => (
        <DataCellText
          primary={formatReviewCandidateTypeLabel(item.candidate_type, t)}
          secondary={formatReviewCandidateStatusLabel(item.status, t)}
        />
      ),
    },
    {
      key: "target",
      header: t("projectOverview.reviewQueue.table.target"),
      width: "w-[20%] min-w-[11rem]",
      renderCell: (item) => (
        <DataCellText
          primary={formatReviewCandidateTargetLabel(item, t)}
          secondary={item.agent_id}
          secondaryMono
          secondaryTruncate
        />
      ),
    },
    {
      key: "created",
      header: t("projectOverview.reviewQueue.table.created"),
      width: "w-[14%] min-w-[10rem]",
      renderCell: (item) => (
        <DataCellText
          primary={formatDashboardDateTime(language, item.created_at)}
          secondary={item.run_id ?? item.trace_id}
          secondaryMono
          secondaryTruncate
        />
      ),
    },
    {
      key: "actions",
      header: t("projectOverview.reviewQueue.table.actions"),
      width: "w-[18%] min-w-[9rem]",
      renderCell: (item) => (
        <ReviewQueueActionCell
          active={activeCandidateId === item.candidate_id}
          onReview={() => onReview(item.candidate_id)}
        />
      ),
    },
  ];
}

export default function ProjectDetailPage() {
  const params = useParams();
  const searchParams = useSearchParams();
  const projectId = params.id as string;
  const { language, t } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);
  const [pairingCode, setPairingCode] = useState<KeeperPairingCodeInfo | null>(null);
  const [pairingError, setPairingError] = useState<string | null>(null);
  const [pairingCopyState, setPairingCopyState] = useState<"idle" | "copied" | "error">("idle");
  const [selectedReviewCandidateId, setSelectedReviewCandidateId] = useState<string | null>(null);
  const [selectedContinuityCandidateId, setSelectedContinuityCandidateId] = useState<string | null>(null);
  const [reviewActionResult, setReviewActionResult] = useState<PostRunReviewDecisionResult | null>(null);
  const [reviewActionError, setReviewActionError] = useState<string | null>(null);
  const [changeActionTargetId, setChangeActionTargetId] = useState<string | null>(null);
  const [changeActionResult, setChangeActionResult] = useState<ChangeDecisionResult | null>(null);
  const [changeActionError, setChangeActionError] = useState<string | null>(null);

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

  const reviewQueueQuery = useQuery({
    queryKey: ["post-run-review", projectId, "candidates"],
    queryFn: () => projectsApi.listPostRunReviewCandidates(projectId, { limit: 12 }),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data,
  });

  const reviewSummaryQuery = useQuery({
    queryKey: ["post-run-review", projectId, "summary"],
    queryFn: () => projectsApi.getPostRunReviewSummary(projectId),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data,
  });

  const channelsQuery = useQuery({
    queryKey: ["project-channels", projectId],
    queryFn: () => channelsApi.list(projectId),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data && projectQuery.data.status !== "archived",
  });

  const keeperSessionsQuery = useQuery({
    queryKey: ["project-sessions", projectId, "web_direct"],
    queryFn: () => projectsApi.listSessions(projectId, { source: "web_direct", limit: 20 }),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data && projectQuery.data.status !== "archived",
  });

  const localChatRoomsQuery = useQuery({
    queryKey: ["project-local-chat-rooms", projectId],
    queryFn: () => projectsApi.listLocalChatRooms(projectId),
    enabled: !e2eMocks && !sampleWorkspace && !!projectQuery.data && projectQuery.data.status !== "archived",
  });

  const project = sampleWorkspace?.project ?? (e2eMocks ? e2eMocks.mockProjectDetail : projectQuery.data);
  const projectPending = e2eMocks ? false : projectQuery.isPending;
  const projectError = e2eMocks ? null : projectQuery.error;
  const changesResponse = sampleWorkspace?.auditEntries ?? (e2eMocks ? e2eMocks.mockChanges : changesQuery.data);
  const changes: ChangeRecord[] = normalizeChangeRecords(changesResponse);
  const businessActionChanges = changes.filter((change) => change.change_type === "business_action");
  const nonBusinessChanges = changes.filter((change) => change.change_type !== "business_action");
  const exceptionsInboxTitle = getExceptionsInboxTitle(businessActionChanges) ?? t("projectOverview.exceptions.title");
  const reviewCandidates = sampleWorkspace ? [] : (e2eMocks ? [] : reviewQueueQuery.data ?? []);
  const reviewSummary = sampleWorkspace ? null : (e2eMocks ? null : reviewSummaryQuery.data);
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
  const hasRuntimeActivity = setupProgress.metrics.keeperSessionCount > 0
    || setupProgress.metrics.localRoomCount > 0
    || (changes?.length ?? 0) > 0;
  const { actionable: actionableReviewCandidates, continuity: continuityReviewCandidates } = partitionReviewCandidates(reviewCandidates);
  const actionableReviewStats = (reviewSummary?.type_stats ?? []).filter((stat) => stat.candidate_type !== "continuity_note");
  const actionablePendingCount = actionableReviewStats.reduce((sum, stat) => sum + (stat.pending_count ?? 0), 0);
  const actionableStaleCount = actionableReviewStats.reduce((sum, stat) => sum + (stat.stale_count ?? 0), 0);
  const actionableExpiredCount = actionableReviewStats.reduce((sum, stat) => sum + (stat.expired_count ?? 0), 0);
  const activeReviewCandidate = actionableReviewCandidates.find((item) => item.candidate_id === selectedReviewCandidateId)
    ?? (reviewActionResult?.reviewed_candidate.candidate_id === selectedReviewCandidateId
      && reviewActionResult.reviewed_candidate.candidate_type !== "continuity_note"
      ? reviewActionResult.reviewed_candidate
      : actionableReviewCandidates[0] ?? null);
  const activeContinuityCandidate = continuityReviewCandidates.find((item) => item.candidate_id === selectedContinuityCandidateId)
    ?? (reviewActionResult?.reviewed_candidate.candidate_id === selectedContinuityCandidateId
      && reviewActionResult.reviewed_candidate.candidate_type === "continuity_note"
      ? reviewActionResult.reviewed_candidate
      : continuityReviewCandidates[0] ?? null);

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

  const reviewCandidate = useMutation({
    mutationFn: ({ candidateId, approved }: { candidateId: string; approved: boolean }) =>
      projectsApi.reviewPostRunReviewCandidate(projectId, candidateId, { approved }),
    onSuccess: async (result) => {
      setReviewActionResult(result);
      setReviewActionError(null);
      if (result.reviewed_candidate.candidate_type === "continuity_note") {
        setSelectedContinuityCandidateId(result.reviewed_candidate.candidate_id);
      } else {
        setSelectedReviewCandidateId(result.reviewed_candidate.candidate_id);
      }
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["post-run-review", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["changes", projectId] }),
      ]);
    },
    onError: (error) => {
      setReviewActionResult(null);
      setReviewActionError(error instanceof Error ? error.message : t("projectOverview.reviewQueue.actions.failed"));
    },
  });

  const reviewChange = useMutation({
    mutationFn: ({ changeId, approved }: { changeId: string; approved: boolean }) =>
      projectsApi.reviewChange(projectId, changeId, { approved }),
    onSuccess: async (result) => {
      setChangeActionTargetId(result.reviewed_change.change_id);
      setChangeActionResult(result);
      setChangeActionError(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["changes", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["project", projectId] }),
      ]);
    },
    onError: (error, variables) => {
      setChangeActionTargetId(variables.changeId);
      setChangeActionResult(null);
      setChangeActionError(error instanceof Error ? error.message : t("projectCommon.change.review.failed"));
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

  const reviewQueueColumns = createReviewQueueColumns({
    language,
    t,
    activeCandidateId: activeReviewCandidate?.candidate_id ?? null,
    onReview: setSelectedReviewCandidateId,
  });
  const continuityNoteColumns = createReviewQueueColumns({
    language,
    t,
    activeCandidateId: activeContinuityCandidate?.candidate_id ?? null,
    onReview: setSelectedContinuityCandidateId,
  });

  if (sampleWorkspace) {
    return (
      <SampleProjectOverview
        projectId={projectId}
        sampleWorkspace={sampleWorkspace}
        language={language}
      />
    );
  }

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

  const archived = project.status === "archived";
  const pairingCommand = pairingCode ? `pair ${pairingCode.code}` : "";
  const showSetupDetails = !archived && (setupDetailsExpanded || isNewlyCreated || pairingCode != null || pairingError != null);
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
        archived
          ? (
            <>
              <ActionLink href={`/projects/${projectId}/runs`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("workspace.tabs.runs")}</ActionLink>
              <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("workspace.tabs.sessions")}</ActionLink>
              <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("workspace.tabs.settings")}</ActionLink>
            </>
          )
          : (
            <>
              <ActionLink href={`/projects/${projectId}/local-chat`} variant="accent" className="flex-1 justify-center sm:flex-none">{t("projectOverview.setupChecklist.openLocalChat")}</ActionLink>
              <ActionLink href={`/projects/${projectId}/usage`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("workspace.tabs.monitoring")}</ActionLink>
              <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("projectOverview.setupChecklist.openSettings")}</ActionLink>
            </>
          )
      )}
    >
      {archived ? (
        <ProjectReadOnlyBanner
          projectId={projectId}
          title={t("projectOverview.archivedBanner.title")}
          description={t("projectOverview.archivedBanner.description")}
        />
      ) : null}

      {isNewlyCreated && !archived ? <ProjectCreatedNotice projectId={projectId} createdFromSample={createdFromSample} /> : null}

      {archived ? (
        <ArchivedProjectInspectionPanel projectId={projectId} />
      ) : (
        <ProjectSetupPanel
          projectId={projectId}
          setupProgress={setupProgress}
          setupSteps={setupSteps}
          compact={hasRuntimeActivity && !isNewlyCreated}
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
      )}

      {businessActionChanges.length > 0 ? (
        <Surface className="min-w-0 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <SectionHeading
              title={exceptionsInboxTitle}
              description={t("projectOverview.exceptions.description")}
            />
            <div className="flex flex-wrap items-center gap-2">
              <Chip tone="warning">{t("projectOverview.exceptions.count", { count: businessActionChanges.length })}</Chip>
              <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}&changeType=business_action`} variant="subtle">
                {t("projectOverview.reviewQueue.detail.openAudit")}
              </ActionLink>
            </div>
          </div>
          <div className="space-y-2">
            {businessActionChanges.map((change) => {
              const displayedChange = (
                changeActionTargetId === change.change_id && changeActionResult
                  ? changeActionResult.reviewed_change
                  : change
              );
              return (
                <ChangeDiff
                  key={change.change_id}
                  change={displayedChange}
                  projectId={projectId}
                  reviewActing={reviewChange.isPending && changeActionTargetId === change.change_id}
                  reviewActionResult={changeActionTargetId === change.change_id ? changeActionResult : null}
                  reviewActionError={changeActionTargetId === change.change_id ? changeActionError : null}
                  onApproveChange={!archived && (displayedChange.status === "pending" || displayedChange.status === "failed")
                    ? () => reviewChange.mutate({ changeId: displayedChange.change_id, approved: true })
                    : undefined}
                  onRejectChange={!archived && (displayedChange.status === "pending" || displayedChange.status === "failed")
                    ? () => reviewChange.mutate({ changeId: displayedChange.change_id, approved: false })
                    : undefined}
                />
              );
            })}
          </div>
        </Surface>
      ) : null}

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
        <Surface className="min-w-0 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <SectionHeading
              title={t("projectOverview.recentChanges.title")}
              description={t("projectOverview.recentChanges.description")}
            />
            <div className="flex flex-wrap items-center gap-2">
              {nonBusinessChanges.length > 0 ? <Chip tone="neutral">{t("projectOverview.recentChanges.count", { count: nonBusinessChanges.length })}</Chip> : null}
              <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">
                {t("projectOverview.reviewQueue.detail.openAudit")}
              </ActionLink>
            </div>
          </div>
          {nonBusinessChanges.length === 0 ? (
            <EmptyState
              title={t("projectOverview.recentChanges.emptyTitle")}
              description={t("projectOverview.recentChanges.emptyDescription")}
              actions={<ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("projectOverview.reviewQueue.detail.openAudit")}</ActionLink>}
            />
          ) : (
            <div className="space-y-2">
              {nonBusinessChanges.map((change) => {
                const displayedChange = (
                  changeActionTargetId === change.change_id && changeActionResult
                    ? changeActionResult.reviewed_change
                    : change
                );
                return (
                  <ChangeDiff
                    key={change.change_id}
                    change={displayedChange}
                    projectId={projectId}
                    reviewActing={reviewChange.isPending && changeActionTargetId === change.change_id}
                    reviewActionResult={changeActionTargetId === change.change_id ? changeActionResult : null}
                    reviewActionError={changeActionTargetId === change.change_id ? changeActionError : null}
                    onApproveChange={!archived && (displayedChange.status === "pending" || displayedChange.status === "failed")
                      ? () => reviewChange.mutate({ changeId: displayedChange.change_id, approved: true })
                      : undefined}
                    onRejectChange={!archived && (displayedChange.status === "pending" || displayedChange.status === "failed")
                      ? () => reviewChange.mutate({ changeId: displayedChange.change_id, approved: false })
                      : undefined}
                  />
                );
              })}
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
              {reviewSummary ? <Chip tone="warning">{t("projectOverview.reviewQueue.count", { count: actionablePendingCount })}</Chip> : null}
              {actionableStaleCount ? <Chip tone="neutral">{t("projectOverview.reviewQueue.staleCount", { count: actionableStaleCount })}</Chip> : null}
              {actionableExpiredCount ? <Chip tone="neutral">{t("projectOverview.reviewQueue.expiredCount", { count: actionableExpiredCount })}</Chip> : null}
              <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">
                {t("projectOverview.reviewQueue.detail.openAudit")}
              </ActionLink>
            </div>
          </div>
          {!actionableReviewCandidates || actionableReviewCandidates.length === 0 ? (
            <EmptyState
              title={t("projectOverview.reviewQueue.emptyTitle")}
              description={t("projectOverview.reviewQueue.emptyDescription")}
              actions={archived
                ? <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="accent">{t("projectOverview.reviewQueue.detail.openAudit")}</ActionLink>
                : (
                  <>
                    <ActionLink href={`/projects/${projectId}/local-chat`} variant="accent">{t("projectOverview.setupChecklist.openLocalChat")}</ActionLink>
                    <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("projectOverview.reviewQueue.detail.openAudit")}</ActionLink>
                  </>
                )}
            />
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                {actionableReviewStats.map((stat) => (
                  <Chip key={stat.candidate_type} tone={(stat.pending_count ?? 0) > 0 ? "warning" : "neutral"}>
                    {t("projectOverview.reviewQueue.summaryByType", {
                      type: formatReviewCandidateTypeLabel(stat.candidate_type, t),
                      count: stat.pending_count ?? 0,
                    })}
                  </Chip>
                ))}
              </div>
              <div className="md:hidden">
                <MobileReviewQueueList
                  items={actionableReviewCandidates}
                  activeCandidateId={activeReviewCandidate?.candidate_id ?? null}
                  onReview={(item) => setSelectedReviewCandidateId(item.candidate_id)}
                />
              </div>
              <DataTable
                ariaLabel={t("projectOverview.reviewQueue.ariaLabel")}
                columns={reviewQueueColumns}
                rows={actionableReviewCandidates}
                getRowKey={(item) => item.candidate_id}
                className="hidden md:block"
              />
              {activeReviewCandidate ? (
                <ReviewQueueDetailPanel
                  item={activeReviewCandidate}
                  projectId={projectId}
                  actionResult={activeReviewCandidate.candidate_id === reviewActionResult?.reviewed_candidate.candidate_id ? reviewActionResult : null}
                  actionError={activeReviewCandidate.candidate_id === selectedReviewCandidateId ? reviewActionError : null}
                  acting={reviewCandidate.isPending}
                  readOnly={archived}
                  onApprove={() => reviewCandidate.mutate({ candidateId: activeReviewCandidate.candidate_id, approved: true })}
                  onReject={() => reviewCandidate.mutate({ candidateId: activeReviewCandidate.candidate_id, approved: false })}
                />
              ) : null}
            </div>
          )}
        </Surface>

        {continuityReviewCandidates.length > 0 ? (
          <Surface className="min-w-0 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <SectionHeading
                title={t("projectOverview.continuityNotes.title")}
                description={t("projectOverview.continuityNotes.description")}
              />
              <div className="flex flex-wrap items-center gap-2">
                <Chip tone="neutral">{t("projectOverview.continuityNotes.count", { count: continuityReviewCandidates.length })}</Chip>
                <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">
                  {t("projectOverview.reviewQueue.detail.openAudit")}
                </ActionLink>
              </div>
            </div>
            <div className="md:hidden">
              <MobileReviewQueueList
                items={continuityReviewCandidates}
                activeCandidateId={activeContinuityCandidate?.candidate_id ?? null}
                onReview={(item) => setSelectedContinuityCandidateId(item.candidate_id)}
              />
            </div>
            <DataTable
              ariaLabel={t("projectOverview.continuityNotes.ariaLabel")}
              columns={continuityNoteColumns}
              rows={continuityReviewCandidates}
              getRowKey={(item) => item.candidate_id}
              className="hidden md:block"
            />
            {activeContinuityCandidate ? (
              <ReviewQueueDetailPanel
                item={activeContinuityCandidate}
                projectId={projectId}
                actionResult={activeContinuityCandidate.candidate_id === reviewActionResult?.reviewed_candidate.candidate_id ? reviewActionResult : null}
                actionError={activeContinuityCandidate.candidate_id === selectedContinuityCandidateId ? reviewActionError : null}
                acting={reviewCandidate.isPending}
                readOnly={archived}
                onApprove={() => reviewCandidate.mutate({ candidateId: activeContinuityCandidate.candidate_id, approved: true })}
                onReject={() => reviewCandidate.mutate({ candidateId: activeContinuityCandidate.candidate_id, approved: false })}
              />
            ) : (
              <EmptyState
                title={t("projectOverview.continuityNotes.emptyTitle")}
                description={t("projectOverview.continuityNotes.emptyDescription")}
              />
            )}
          </Surface>
        ) : null}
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
            description={archived ? t("projectOverview.agents.archivedEmptyDescription") : t("projectOverview.agents.emptyDescription")}
            actions={archived
              ? <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle">{t("projectOverview.reviewQueue.detail.openSessions")}</ActionLink>
              : <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">{t("projectOverview.setupChecklist.openLocalChat")}</ActionLink>}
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
            description={archived ? t("projectOverview.scouts.archivedEmptyDescription") : t("projectOverview.scouts.emptyDescription")}
            actions={archived
              ? <ActionLink href={`/projects/${projectId}/runs`} variant="subtle">{t("workspace.tabs.runs")}</ActionLink>
              : <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">{t("projectOverview.setupChecklist.openSettings")}</ActionLink>}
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

function normalizeChangeRecords(changes: ChangeRecord[] | ChangeRecordPage | undefined): ChangeRecord[] {
  if (!changes) {
    return [];
  }
  return Array.isArray(changes) ? changes : changes.items ?? [];
}

function getExceptionsInboxTitle(changes: ChangeRecord[]): string | null {
  for (const change of changes) {
    const parsed = parseOperationalActionMetadata(change.proposal_metadata);
    if (parsed.isValid) {
      return parsed.metadata.display.inboxTitle;
    }
  }
  return null;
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

function ArchivedProjectInspectionPanel({
  projectId,
}: {
  projectId: string;
}) {
  const { t } = useDashboardLanguage();

  return (
    <Surface tone="tint" className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-3xl">
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectOverview.archivedInspection.title")}</h2>
          <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
            {t("projectOverview.archivedInspection.description")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle">{t("projectOverview.reviewQueue.detail.openSessions")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/runs`} variant="subtle">{t("workspace.tabs.runs")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">{t("workspace.tabs.settings")}</ActionLink>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Surface tone="muted" padding="compact" className="space-y-2 shadow-none">
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">{t("projectOverview.archivedInspection.workflowsTitle")}</h3>
          <p className="text-sm leading-6 text-[var(--text-secondary)]">
            {t("projectOverview.archivedInspection.workflowsDescription")}
          </p>
        </Surface>
        <Surface tone="muted" padding="compact" className="space-y-2 shadow-none">
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">{t("projectOverview.archivedInspection.configTitle")}</h3>
          <p className="text-sm leading-6 text-[var(--text-secondary)]">
            {t("projectOverview.archivedInspection.configDescription")}
          </p>
        </Surface>
      </div>
    </Surface>
  );
}

function ProjectSetupPanel({
  projectId,
  setupProgress,
  setupSteps,
  compact,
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
  compact: boolean;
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
  const showCompactGuide = compact && !showDetails && !pairingCode && !pairingError;

  if (showCompactGuide) {
    return (
      <Surface id="keeper-pairing" padding="compact" className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectOverview.setupChecklist.title")}</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {t("projectOverview.setupChecklist.collapsedDescription")}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">{t("projectOverview.setupChecklist.openLocalChat")}</ActionLink>
            <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">{t("projectOverview.setupChecklist.openSettings")}</ActionLink>
            {canGeneratePairing ? (
              <Button
                type="button"
                variant="primary"
                onClick={onGeneratePairing}
                disabled={generatingPairing}
              >
                {generatingPairing ? t("projectOverview.shared.generating") : t("projectOverview.pairing.generate")}
              </Button>
            ) : null}
            <Button type="button" variant="ghost" onClick={onToggleDetails}>
              {t("projectOverview.setupChecklist.showDetails")}
            </Button>
          </div>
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
      </Surface>
    );
  }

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
  activeCandidateId,
  onReview,
}: {
  items: ReviewQueueCandidate[];
  activeCandidateId: string | null;
  onReview: (item: ReviewQueueCandidate) => void;
}) {
  const { language, t } = useDashboardLanguage();

  return (
    <div className="space-y-3">
      {items.map((item) => {
        const active = activeCandidateId === item.candidate_id;

        return (
          <Surface
            key={item.candidate_id}
            tone={active ? "tint" : "muted"}
            padding="compact"
            className="space-y-3 shadow-none"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]">
                  {item.summary}
                </p>
                <p className="mt-1 break-all font-mono text-xs text-[var(--text-secondary)]">
                  {item.agent_id}
                </p>
              </div>
              <Chip tone={getReviewCandidateStatusTone(item.status)}>
                {formatReviewCandidateStatusLabel(item.status, t)}
              </Chip>
            </div>

            <div className="flex flex-wrap gap-2">
              <Chip tone={getReviewCandidateTypeTone(item.candidate_type)}>
                {formatReviewCandidateTypeLabel(item.candidate_type, t)}
              </Chip>
              <Chip tone="neutral">{formatReviewCandidateTargetLabel(item, t)}</Chip>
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
  actionResult,
  actionError,
  acting,
  onApprove,
  onReject,
  readOnly = false,
}: {
  item: ReviewQueueCandidate;
  projectId: string;
  actionResult: ReviewQueueActionResult | null;
  actionError: string | null;
  acting: boolean;
  onApprove: () => void;
  onReject: () => void;
  readOnly?: boolean;
}) {
  const { language, t } = useDashboardLanguage();
  const actionAvailability = getReviewActionAvailability(item, t);
  const evidenceRefs = item.evidence_refs ?? [];
  const patchPreview = item.detail_payload?.payload_type === "installed_skill_patch"
    ? summarizeInstalledSkillPatchPreview(item.detail_payload.patch_preview)
    : null;

  return (
    <Surface id="review-queue-detail" tone="muted" padding="compact" className="space-y-4 shadow-none">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-3xl">
          <h3 className="text-base font-semibold text-[var(--text-primary)]">
            {item.summary}
          </h3>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {getReviewCandidateDetailDescription(item, t)}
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
        <Chip tone={getReviewCandidateStatusTone(item.status)}>{formatReviewCandidateStatusLabel(item.status, t)}</Chip>
        <Chip tone={getReviewCandidateTypeTone(item.candidate_type)}>{formatReviewCandidateTypeLabel(item.candidate_type, t)}</Chip>
        <Chip tone="neutral">{t("projectOverview.reviewQueue.detail.runtimeManaged")}</Chip>
      </div>

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.target")}
          value={formatReviewCandidateTargetLabel(item, t)}
        />
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.targetSurface")}
          value={item.target_surface}
        />
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.agent")}
          value={item.agent_id}
          mono
          breakAll
        />
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.created")}
          value={formatDashboardDateTime(language, item.created_at)}
        />
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.status")}
          value={formatReviewCandidateStatusLabel(item.status, t)}
        />
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.trace")}
          value={item.run_id ?? item.trace_id}
          mono
          breakAll
        />
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.reviewCount")}
          value={String(item.review_count)}
        />
        <DetailCard
          label={t("projectOverview.reviewQueue.detail.expires")}
          value={formatOptionalDateTime(item.expires_at, language, t)}
        />
      </div>

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {renderCandidateDetailCards(item, language, t)}
      </div>

      {item.rationale ? (
        <div className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("projectOverview.reviewQueue.detail.rationale")}
          </p>
          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
            <p className="whitespace-pre-wrap break-words text-sm leading-6 text-[var(--text-primary)]">
              {item.rationale}
            </p>
          </div>
        </div>
      ) : null}

      {patchPreview ? (
        <div className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("projectOverview.reviewQueue.detail.patchPreview")}
          </p>
          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
            <div className="flex flex-wrap gap-2">
              {patchPreview.files.map((file) => (
                <Chip key={file.path} tone="neutral">
                  {t("projectOverview.reviewQueue.detail.patchFile", {
                    path: file.path,
                    count: file.replacementCount,
                  })}
                </Chip>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      {evidenceRefs.length > 0 ? (
        <div className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("projectOverview.reviewQueue.detail.evidence")}
          </p>
          <div className="grid gap-3 md:grid-cols-2">
            {evidenceRefs.map((ref) => (
              <div
                key={`${ref.ref_type}-${ref.ref_id}`}
                className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3"
              >
                <div className="flex flex-wrap gap-2">
                  <Chip tone="neutral">{ref.ref_type.replace(/_/g, " ")}</Chip>
                  {ref.label ? <Chip tone="neutral">{ref.label}</Chip> : null}
                </div>
                <p className="mt-3 break-all font-mono text-xs text-[var(--text-secondary)]">{ref.ref_id}</p>
                {ref.excerpt ? (
                  <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6 text-[var(--text-primary)]">
                    {ref.excerpt}
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {actionResult ? (
        <div className={`rounded-[1rem] border px-4 py-3 text-sm ${
          actionResult.result_status === "failed"
            ? "border-rose-200 bg-rose-50 text-rose-700"
            : "border-emerald-200 bg-emerald-50 text-emerald-900"
        }`}>
          <p>{actionResult.message}</p>
          {actionResult.change_id ? (
            <div className="mt-2">
              <ActionLink
                href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}&changeId=${encodeURIComponent(actionResult.change_id)}`}
                variant="inline"
                className="text-sm font-medium"
              >
                {t("projectOverview.reviewQueue.detail.openGovernedChange")}
              </ActionLink>
            </div>
          ) : null}
        </div>
      ) : null}

      {actionError ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {actionError}
        </div>
      ) : null}

      <div className="space-y-3 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("projectOverview.reviewQueue.detail.reviewAction")}
          </p>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            {readOnly ? t("projectOverview.reviewQueue.detail.archivedReadOnly") : getReviewActionHelpText(item, t)}
          </p>
        </div>
        {readOnly ? null : (
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={!actionAvailability.canApprove || acting}
              onClick={onApprove}
            >
              {getApproveActionLabel(item, t)}
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={!actionAvailability.canReject || acting}
              onClick={onReject}
            >
              {getRejectActionLabel(item, t)}
            </Button>
          </div>
        )}
        {!readOnly && actionAvailability.unavailableMessage ? (
          <p className="text-sm text-[var(--text-secondary)]">{actionAvailability.unavailableMessage}</p>
        ) : null}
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

function getReviewCandidateStatusTone(
  status: ReviewQueueCandidate["status"],
): "success" | "warning" | "danger" | "info" | "neutral" {
  switch (status) {
    case "pending":
      return "warning";
    case "approved":
      return "info";
    case "applied":
      return "success";
    case "failed":
      return "danger";
    case "rejected":
    case "expired":
      return "neutral";
  }
  return "neutral";
}

function getReviewCandidateTypeTone(
  candidateType: string,
): "accent" | "info" | "neutral" {
  switch (candidateType) {
    case "durable_fact":
      return "accent";
    case "installed_skill_patch":
      return "info";
    case "continuity_note":
      return "neutral";
  }
  return "neutral";
}

function formatReviewCandidateTypeLabel(
  candidateType: string,
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<string, string> = {
    durable_fact: t("projectOverview.reviewQueue.type.durableFact"),
    installed_skill_patch: t("projectOverview.reviewQueue.type.installedSkillPatch"),
    continuity_note: t("projectOverview.reviewQueue.type.continuityNote"),
  };
  return labels[candidateType] ?? candidateType.replace(/_/g, " ");
}

function formatReviewCandidateStatusLabel(
  status: ReviewQueueCandidate["status"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<ReviewQueueCandidate["status"], string> = {
    pending: t("projectOverview.reviewQueue.status.pending"),
    approved: t("projectOverview.reviewQueue.status.approved"),
    rejected: t("projectOverview.reviewQueue.status.rejected"),
    applied: t("projectOverview.reviewQueue.status.applied"),
    failed: t("projectOverview.reviewQueue.status.failed"),
    expired: t("projectOverview.reviewQueue.status.expired"),
  };
  return labels[status];
}

function formatReviewCandidateTargetLabel(
  item: ReviewQueueCandidate,
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  if (item.detail_payload?.payload_type === "durable_fact") {
    return item.detail_payload.suggested_destination;
  }
  if (item.detail_payload?.payload_type === "installed_skill_patch") {
    return item.detail_payload.skill_name;
  }
  return t("projectOverview.reviewQueue.target.runtimeContinuity");
}

function formatOptionalDateTime(
  value: string | null | undefined,
  language: ReturnType<typeof useDashboardLanguage>["language"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  return value ? formatDashboardDateTime(language, value) : t("projectOverview.reviewQueue.detail.notAvailable");
}

function getReviewCandidateDetailDescription(
  item: ReviewQueueCandidate,
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  if (item.candidate_type === "durable_fact") {
    return t("projectOverview.reviewQueue.detail.descriptionDurableFact");
  }
  if (item.candidate_type === "installed_skill_patch") {
    return t("projectOverview.reviewQueue.detail.descriptionInstalledSkillPatch");
  }
  return t("projectOverview.reviewQueue.detail.descriptionContinuityNote");
}

function getReviewActionHelpText(
  item: ReviewQueueCandidate,
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  if (item.status !== "pending") {
    return t("projectOverview.reviewQueue.detail.reviewClosed");
  }
  if (item.candidate_type === "durable_fact") {
    return t("projectOverview.reviewQueue.detail.helpDurableFact");
  }
  if (item.candidate_type === "installed_skill_patch") {
    return t("projectOverview.reviewQueue.detail.helpInstalledSkillPatch");
  }
  return t("projectOverview.reviewQueue.detail.helpContinuityNote");
}

function getApproveActionLabel(
  item: ReviewQueueCandidate,
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  if (item.candidate_type === "continuity_note") {
    return t("projectOverview.reviewQueue.actions.approve");
  }
  return t("projectOverview.reviewQueue.actions.approveAndApply");
}

function getRejectActionLabel(
  item: ReviewQueueCandidate,
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  return item.candidate_type === "continuity_note"
    ? t("projectOverview.reviewQueue.actions.dismiss")
    : t("projectOverview.reviewQueue.actions.reject");
}

function getReviewActionAvailability(
  item: ReviewQueueCandidate,
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  if (item.status !== "pending") {
    return {
      canApprove: false,
      canReject: false,
      unavailableMessage: null,
    };
  }
  if (item.candidate_type === "continuity_note") {
    return {
      canApprove: false,
      canReject: true,
      unavailableMessage: t("projectOverview.reviewQueue.detail.approveUnavailable"),
    };
  }
  return {
    canApprove: true,
    canReject: true,
    unavailableMessage: null,
  };
}

function renderCandidateDetailCards(
  item: ReviewQueueCandidate,
  language: ReturnType<typeof useDashboardLanguage>["language"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  if (item.detail_payload?.payload_type === "durable_fact") {
    return [
      (
        <DetailCard
          key="destination"
          label={t("projectOverview.reviewQueue.detail.destination")}
          value={item.detail_payload.suggested_destination}
          mono
          breakAll
        />
      ),
      (
        <DetailCard
          key="fact-category"
          label={t("projectOverview.reviewQueue.detail.factCategory")}
          value={item.detail_payload.fact_category}
        />
      ),
      (
        <DetailCard
          key="risk"
          label={t("projectOverview.reviewQueue.detail.risk")}
          value={capitalize(item.detail_payload.promotion_risk)}
        />
      ),
    ];
  }

  if (item.detail_payload?.payload_type === "installed_skill_patch") {
    return [
      (
        <DetailCard
          key="target-agent"
          label={t("projectOverview.reviewQueue.detail.targetAgent")}
          value={item.detail_payload.target_agent_id}
          mono
          breakAll
        />
      ),
      (
        <DetailCard
          key="skill-name"
          label={t("projectOverview.reviewQueue.detail.skill")}
          value={item.detail_payload.skill_name}
        />
      ),
      (
        <DetailCard
          key="local-path"
          label={t("projectOverview.reviewQueue.detail.localPath")}
          value={item.detail_payload.local_path}
          mono
          breakAll
        />
      ),
    ];
  }

  return [
    (
      <DetailCard
        key="note-class"
        label={t("projectOverview.reviewQueue.detail.noteClass")}
        value={item.detail_payload?.payload_type === "continuity_note" && item.detail_payload.note_class
          ? item.detail_payload.note_class
          : t("projectOverview.reviewQueue.detail.notAvailable")}
      />
    ),
    (
      <DetailCard
        key="last-reviewed"
        label={t("projectOverview.reviewQueue.detail.lastReviewed")}
        value={formatOptionalDateTime(item.last_reviewed_at, language, t)}
      />
    ),
    (
      <DetailCard
        key="expired-at"
        label={t("projectOverview.reviewQueue.detail.expired")}
        value={formatOptionalDateTime(item.expired_at, language, t)}
      />
    ),
  ];
}

function summarizeInstalledSkillPatchPreview(raw: string) {
  try {
    const parsed = JSON.parse(raw) as { files?: Array<{ path?: string; replacements?: unknown[] }> };
    const files = (parsed.files ?? [])
      .filter((entry) => typeof entry.path === "string" && entry.path.length > 0)
      .map((entry) => ({
        path: entry.path as string,
        replacementCount: Array.isArray(entry.replacements) ? entry.replacements.length : 0,
      }));
    if (files.length === 0) {
      return null;
    }
    return { files };
  } catch {
    return null;
  }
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
