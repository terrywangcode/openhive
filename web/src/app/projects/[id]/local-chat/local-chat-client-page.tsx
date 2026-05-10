"use client";

import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ConversationTranscript } from "@/components/conversation-transcript";
import { ProjectReadOnlyBanner } from "@/components/project-read-only-banner";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { cx } from "@/components/ui/cx";
import { EmptyState } from "@/components/ui/empty-state";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { TextField } from "@/components/ui/text-field";
import { projectsApi } from "@/lib/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardDate } from "@/lib/dashboard-format";
import { useConversationTranscriptHistory } from "@/lib/transcript-history";
import {
  getLocalChatActors,
  type LocalChatActorKey,
  pickLatestRoomId,
  pickLatestSessionId,
  resolveLocalChatActor,
} from "./local-chat-utils";

const TEXTAREA_CLASS =
  "w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3.5 py-3 text-sm text-[var(--text-primary)] transition outline-none hover:border-[var(--border-strong)] focus:border-[var(--border-strong)] focus:bg-[#fbfbf9] focus:shadow-[0_0_0_3px_rgba(17,23,20,0.04)]";
const CHAT_PANEL_CLASS =
  "mt-1 flex min-h-[34rem] flex-1 flex-col overflow-hidden rounded-[1.25rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] xl:min-h-[42rem] xl:max-h-[calc(100vh-6rem)]";
const CHAT_PANEL_HEADER_CLASS =
  "flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3";
const CHAT_PANEL_BODY_CLASS = "relative min-h-[18rem] flex-1 overflow-y-auto px-4 py-4 scroll-pb-40 xl:min-h-[22rem]";
const CHAT_PANEL_FOOTER_CLASS =
  "sticky bottom-0 z-10 border-t border-[var(--border-subtle)] bg-[color:rgba(250,250,248,0.94)] px-4 py-4 backdrop-blur";

function SessionPill({
  active,
  children,
  onClick,
}: {
  active: boolean;
  children: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cx(
        "h-8 shrink-0 cursor-pointer rounded-full border px-[11px] text-[0.78rem] font-medium leading-[1.2] shadow-[var(--dashboard-shadow-soft)] transition",
        active
          ? "border-[var(--border-strong)] bg-[var(--text-primary)] text-white"
          : "border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)]",
      )}
    >
      {children}
    </button>
  );
}

export default function LocalChatClientPage() {
  const params = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const projectId = params.id as string;
  const [keeperDraft, setKeeperDraft] = useState("");
  const [selectedKeeperSessionId, setSelectedKeeperSessionId] = useState<string | null>(null);
  const [newRoomName, setNewRoomName] = useState("");
  const [newRoomDescription, setNewRoomDescription] = useState("");
  const [selectedRoomId, setSelectedRoomId] = useState<string | null>(null);
  const [showRoomSetup, setShowRoomSetup] = useState(false);
  const [roomDraft, setRoomDraft] = useState("");
  const [actorKey, setActorKey] = useState<LocalChatActorKey>("operator");
  const [customActorName, setCustomActorName] = useState("");
  const { language, t } = useDashboardLanguage();

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
  });

  const { data: keeperSessions = [] } = useQuery({
    queryKey: ["local-chat-keeper-sessions", projectId],
    queryFn: () =>
      projectsApi.listSessions(projectId, {
        source: "web_direct",
        limit: 20,
      }),
    enabled: !!project && project.status !== "archived",
  });

  const activeKeeperSessionId = useMemo(
    () => pickLatestSessionId(keeperSessions, selectedKeeperSessionId),
    [keeperSessions, selectedKeeperSessionId],
  );

  const { data: rooms = [] } = useQuery({
    queryKey: ["local-chat-rooms", projectId],
    queryFn: () => projectsApi.listLocalChatRooms(projectId),
    enabled: !!project && project.status !== "archived",
  });

  const activeRoomId = useMemo(
    () => pickLatestRoomId(rooms, selectedRoomId),
    [rooms, selectedRoomId],
  );
  const activeKeeperSession = useMemo(
    () => keeperSessions.find((session) => session.session_id === activeKeeperSessionId) ?? null,
    [activeKeeperSessionId, keeperSessions],
  );
  const activeRoom = useMemo(
    () => rooms.find((room) => room.room_id === activeRoomId) ?? null,
    [activeRoomId, rooms],
  );
  const {
    messages: keeperMessages,
    isLoading: isKeeperHistoryLoading,
    isLoadingOlder: isKeeperHistoryLoadingOlder,
    error: keeperHistoryError,
    scrollRegionRef: keeperScrollRegionRef,
    handleScroll: handleKeeperHistoryScroll,
    showJumpToLatest: showKeeperJumpToLatest,
    scrollToLatest: scrollKeeperHistoryToLatest,
  } = useConversationTranscriptHistory({
    projectId,
    queryKey: ["local-chat-session-messages", projectId, activeKeeperSessionId],
    sessionId: activeKeeperSessionId,
  });
  const {
    messages: roomMessages,
    isLoading: isRoomHistoryLoading,
    isLoadingOlder: isRoomHistoryLoadingOlder,
    error: roomHistoryError,
    scrollRegionRef: roomScrollRegionRef,
    handleScroll: handleRoomHistoryScroll,
    showJumpToLatest: showRoomJumpToLatest,
    scrollToLatest: scrollRoomHistoryToLatest,
  } = useConversationTranscriptHistory({
    projectId,
    queryKey: ["local-chat-session-messages", projectId, activeRoom?.transcript_session_id ?? null],
    sessionId: activeRoom?.transcript_session_id ?? null,
  });

  const sendKeeperMessage = useMutation({
    mutationFn: async (contentText: string) => {
      const trimmed = contentText.trim();
      if (!trimmed) {
        throw new Error(t("localChat.errors.emptyKeeperMessage"));
      }
      if (activeKeeperSessionId) {
        return projectsApi.postSessionMessage(projectId, activeKeeperSessionId, {
          content_text: trimmed,
        });
      }
      return projectsApi.createKeeperSession(projectId, {
        content_text: trimmed,
      });
    },
    onSuccess: async (session) => {
      setKeeperDraft("");
      setSelectedKeeperSessionId(session.session_id);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["local-chat-keeper-sessions", projectId] }),
        queryClient.invalidateQueries({
          queryKey: ["local-chat-session-messages", projectId, session.session_id],
        }),
      ]);
    },
  });

  const createRoom = useMutation({
    mutationFn: async () => {
      const roomName = newRoomName.trim();
      if (!roomName) {
        throw new Error(t("localChat.errors.emptyRoomName"));
      }
      return projectsApi.createLocalChatRoom(projectId, {
        room_name: roomName,
        role_description: newRoomDescription.trim() || undefined,
      });
    },
    onSuccess: async (room) => {
      setNewRoomName("");
      setNewRoomDescription("");
      setSelectedRoomId(room.room_id);
      setShowRoomSetup(false);
      await queryClient.invalidateQueries({ queryKey: ["local-chat-rooms", projectId] });
    },
  });

  const sendRoomMessage = useMutation({
    mutationFn: async (contentText: string) => {
      if (!activeRoomId) {
        throw new Error(t("localChat.errors.roomRequired"));
      }
      const trimmed = contentText.trim();
      if (!trimmed) {
        throw new Error(t("localChat.errors.emptyRoomMessage"));
      }
      const actor = resolveLocalChatActor(actorKey, customActorName, language);
      return projectsApi.postLocalChatRoomMessage(projectId, activeRoomId, {
        sender_id: actor.senderId,
        sender_name: actor.senderName,
        content_text: trimmed,
      });
    },
    onSuccess: async (room) => {
      setRoomDraft("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["local-chat-rooms", projectId] }),
        room.transcript_session_id
          ? queryClient.invalidateQueries({
              queryKey: ["local-chat-session-messages", projectId, room.transcript_session_id],
            })
          : Promise.resolve(),
      ]);
    },
  });

  const activeRoomCount = rooms.length;
  const keeperMessageCount = activeKeeperSession?.message_count ?? keeperMessages.length;
  const localActors = getLocalChatActors(language);
  const senderOptions = [
    ...localActors.map((actor) => ({
      value: actor.key,
      label: actor.label,
    })),
    { value: "custom", label: t("localChat.actor.custom") },
  ];
  const showIntroStrip = keeperSessions.length === 0 && activeRoomCount === 0;
  const isRoomSetupExpanded = activeRoomCount === 0 || showRoomSetup;

  if (projectPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{t("localChat.page.loading")}</div>
      </div>
    );
  }

  if (projectError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">{t("localChat.page.failed")}</div>
      </div>
    );
  }

  if (project.status === "archived") {
    return (
      <ProjectWorkspaceShell
        project={project}
        projectId={projectId}
        title={project.project_name}
        subtitle={t("localChat.page.subtitleCompact")}
        actions={(
          <>
            <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("localChat.page.sessionArchive")}</ActionLink>
            <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("localChat.page.projectSettings")}</ActionLink>
          </>
        )}
      >
        <ProjectReadOnlyBanner
          projectId={projectId}
          title={t("projectOverview.archivedBanner.title")}
          description={t("projectOverview.archivedBanner.description")}
        />
        <EmptyState
          title={t("localChat.page.archivedTitle")}
          description={t("localChat.page.archivedDescription")}
          actions={(
            <>
              <ActionLink href={`/projects/${projectId}/sessions`} variant="accent">{t("localChat.page.sessionArchive")}</ActionLink>
              <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("projectOverview.reviewQueue.detail.openAudit")}</ActionLink>
            </>
          )}
        />
      </ProjectWorkspaceShell>
    );
  }

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle={t("localChat.page.subtitleCompact")}
      actions={(
        <>
          <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("localChat.page.sessionArchive")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/usage`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("localChat.page.monitoring")}</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle" className="flex-1 justify-center sm:flex-none">{t("localChat.page.projectSettings")}</ActionLink>
        </>
      )}
    >
      {showIntroStrip ? (
        <Surface tone="tint" padding="compact" className="flex flex-wrap items-start justify-between gap-3">
          <p className="max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            {t("localChat.page.description")}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone="neutral">
              {keeperSessions.length} {t(keeperSessions.length === 1 ? "localChat.page.keeperSessionSingular" : "localChat.page.keeperSessionPlural")}
            </Chip>
            <Chip tone="neutral">
              {activeRoomCount} {t("localChat.page.scoutRoomPlural")}
            </Chip>
          </div>
        </Surface>
      ) : null}

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Surface className="flex min-h-[42rem] flex-col gap-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("localChat.page.keeper.title")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("localChat.page.keeper.description")}
              </p>
            </div>
            <div className="flex w-full flex-wrap items-center justify-between gap-2 sm:w-auto sm:justify-end">
              <Chip tone="neutral">
                {keeperSessions.length} {t(keeperSessions.length === 1 ? "localChat.page.keeperSessionSingular" : "localChat.page.keeperSessionPlural")}
              </Chip>
              {activeKeeperSessionId ? (
                <ActionLink href={`/projects/${projectId}/sessions/${activeKeeperSessionId}`} variant="subtle" className="w-full justify-center sm:w-auto">
                  {t("localChat.page.openSessionDetail")}
                </ActionLink>
              ) : null}
            </div>
          </div>

          {keeperSessions.length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {keeperSessions.map((session) => {
                const sessionUnit = t(session.message_count === 1 ? "localChat.page.msgSingular" : "localChat.page.msgPlural");
                return (
                  <SessionPill
                    key={session.session_id}
                    active={session.session_id === activeKeeperSessionId}
                    onClick={() => setSelectedKeeperSessionId(session.session_id)}
                  >
                    {t("localChat.page.sessionPill", {
                      date: formatDashboardDate(language, session.last_message_at),
                      count: session.message_count,
                      unit: sessionUnit,
                    })}
                  </SessionPill>
                );
              })}
            </div>
          ) : null}

          <div className={CHAT_PANEL_CLASS}>
            <div className={CHAT_PANEL_HEADER_CLASS}>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{t("localChat.page.transcript")}</p>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("localChat.page.transcriptDescription")}
                </p>
              </div>
              <Chip tone="neutral">
                {keeperMessageCount} {t(keeperMessageCount === 1 ? "localChat.page.messageCountSingular" : "localChat.page.messageCountPlural")}
              </Chip>
            </div>
            <div
              ref={keeperScrollRegionRef}
              data-testid="keeper-transcript-scroll-region"
              className={CHAT_PANEL_BODY_CLASS}
              onScroll={handleKeeperHistoryScroll}
            >
              {isKeeperHistoryLoadingOlder ? (
                <div className="mb-3 flex justify-center">
                  <Chip tone="neutral">{t("localChat.page.loadingHistory")}</Chip>
                </div>
              ) : null}
              {keeperHistoryError ? (
                <div className="mb-3 text-sm text-[var(--danger-primary)]">{keeperHistoryError.message}</div>
              ) : null}
              {!isKeeperHistoryLoading && showKeeperJumpToLatest ? (
                <div className="sticky bottom-3 z-10 mb-3 flex justify-center">
                  <Button type="button" size="sm" variant="secondary" onClick={scrollKeeperHistoryToLatest}>
                    {t("localChat.page.jumpToLatest")}
                  </Button>
                </div>
              ) : null}
              {isKeeperHistoryLoading && keeperMessages.length === 0 ? (
                <div className="flex min-h-40 items-center justify-center text-sm text-[var(--text-secondary)]">
                  {t("localChat.page.loadingHistory")}
                </div>
              ) : (
                <ConversationTranscript
                  messages={keeperMessages}
                  projectId={projectId}
                  variant="chat"
                />
              )}
            </div>

            <div className={CHAT_PANEL_FOOTER_CLASS}>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                  {t("localChat.page.messageToKeeper")}
                </p>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("localChat.page.replyToKeeperDescription")}
                </p>
              </div>

              <form
                className="mt-4 space-y-3"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (sendKeeperMessage.isPending) {
                    return;
                  }
                  sendKeeperMessage.mutate(keeperDraft);
                }}
              >
                <label className="block">
                  <span className="sr-only">{t("localChat.page.messageToKeeper")}</span>
                  <textarea
                    value={keeperDraft}
                    onChange={(event) => setKeeperDraft(event.target.value)}
                    rows={4}
                    placeholder={t("localChat.page.messageToKeeperPlaceholder")}
                    className={TEXTAREA_CLASS}
                  />
                </label>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-sm text-[var(--danger-primary)]">
                    {sendKeeperMessage.error instanceof Error ? sendKeeperMessage.error.message : ""}
                  </div>
                  <Button
                    type="submit"
                    size="sm"
                    className="w-full justify-center sm:w-auto"
                    disabled={sendKeeperMessage.isPending || keeperDraft.trim().length === 0}
                  >
                    {sendKeeperMessage.isPending
                      ? t("localChat.page.sending")
                      : activeKeeperSessionId
                        ? t("localChat.page.sendToKeeper")
                        : t("localChat.page.startKeeperChat")}
                  </Button>
                </div>
              </form>
            </div>
          </div>
        </Surface>

        <Surface className="flex min-h-[42rem] flex-col gap-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("localChat.page.room.title")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("localChat.page.room.description")}
              </p>
            </div>
            <div className="flex w-full flex-wrap items-center justify-between gap-2 sm:w-auto sm:justify-end">
              <Chip tone="neutral">
                {activeRoomCount} {t(activeRoomCount === 1 ? "localChat.page.scoutRoomSingular" : "localChat.page.scoutRoomPlural")}
              </Chip>
              {activeRoom?.transcript_session_id ? (
                <ActionLink href={`/projects/${projectId}/sessions/${activeRoom.transcript_session_id}`} variant="subtle" className="w-full justify-center sm:w-auto">
                  {t("localChat.page.openSessionDetail")}
                </ActionLink>
              ) : null}
            </div>
          </div>

          <Surface tone="muted" padding="compact" className="space-y-4 shadow-none">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{t("localChat.page.newRoom")}</p>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {isRoomSetupExpanded
                    ? t("localChat.page.newRoomDescription")
                    : t("localChat.page.newRoomCollapsedDescription")}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Chip tone="neutral">{t("localChat.page.localOnly")}</Chip>
                {activeRoomCount > 0 ? (
                  <Button
                    type="button"
                    size="sm"
                    variant={isRoomSetupExpanded ? "secondary" : "primary"}
                    onClick={() => setShowRoomSetup((current) => !current)}
                    className="w-full justify-center sm:w-auto"
                  >
                    {isRoomSetupExpanded
                      ? t("localChat.page.hideRoomSetup")
                      : t("localChat.page.showRoomSetup")}
                  </Button>
                ) : null}
              </div>
            </div>

            {isRoomSetupExpanded ? (
              <form
                className="space-y-3"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (createRoom.isPending) {
                    return;
                  }
                  createRoom.mutate();
                }}
              >
                <TextField
                  label={t("localChat.page.roomName")}
                  value={newRoomName}
                  onChange={(event) => setNewRoomName(event.target.value)}
                  placeholder={t("localChat.page.roomNamePlaceholder")}
                />
                <label className="block">
                  <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">{t("localChat.page.scoutRoleOptional")}</span>
                  <textarea
                    value={newRoomDescription}
                    onChange={(event) => setNewRoomDescription(event.target.value)}
                    rows={2}
                    placeholder={t("localChat.page.scoutRolePlaceholder")}
                    className={TEXTAREA_CLASS}
                  />
                </label>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-sm text-[var(--danger-primary)]">
                    {createRoom.error instanceof Error ? createRoom.error.message : ""}
                  </div>
                  <Button
                    type="submit"
                    size="sm"
                    className="w-full justify-center sm:w-auto"
                    disabled={createRoom.isPending || newRoomName.trim().length === 0}
                  >
                    {createRoom.isPending ? t("localChat.page.creating") : t("localChat.page.createScoutRoom")}
                  </Button>
                </div>
              </form>
            ) : null}
          </Surface>

          {rooms.length === 0 ? (
            <EmptyState
              title={t("localChat.page.noScoutRoomsTitle")}
              description={t("localChat.page.noScoutRoomsDescription")}
            />
          ) : (
            <div className="flex min-h-0 flex-1 flex-col space-y-4">
              <div className="flex flex-wrap gap-2">
                {rooms.map((room) => (
                  <SessionPill
                    key={room.room_id}
                    active={room.room_id === activeRoomId}
                    onClick={() => setSelectedRoomId(room.room_id)}
                  >
                    {room.room_name}
                  </SessionPill>
                ))}
              </div>

              {activeRoom ? (
                <div className={CHAT_PANEL_CLASS}>
                  <div className={CHAT_PANEL_HEADER_CLASS}>
                    <div>
                      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                        {t("localChat.page.activeRoom")}
                      </p>
                      <h3 className="mt-1 text-base font-semibold text-[var(--text-primary)]">{activeRoom.room_name}</h3>
                      <p className="mt-1 text-sm text-[var(--text-secondary)]">
                        {t("localChat.page.scoutAgentHandles", { agentId: activeRoom.scout_agent_id })}
                      </p>
                    </div>
                    <div className="text-right text-xs text-[var(--text-secondary)]">
                      <div>{activeRoom.message_count ?? roomMessages.length} {t((activeRoom.message_count ?? roomMessages.length) === 1 ? "localChat.page.messageCountSingular" : "localChat.page.messageCountPlural")}</div>
                      <div>{t("localChat.page.latestTrace", { traceId: activeRoom.last_trace_id ?? t("localChat.page.pending") })}</div>
                    </div>
                  </div>

                  <div
                    ref={roomScrollRegionRef}
                    data-testid="room-transcript-scroll-region"
                    className={CHAT_PANEL_BODY_CLASS}
                    onScroll={handleRoomHistoryScroll}
                  >
                    {isRoomHistoryLoadingOlder ? (
                      <div className="mb-3 flex justify-center">
                        <Chip tone="neutral">{t("localChat.page.loadingHistory")}</Chip>
                      </div>
                    ) : null}
                    {roomHistoryError ? (
                      <div className="mb-3 text-sm text-[var(--danger-primary)]">{roomHistoryError.message}</div>
                    ) : null}
                    {!isRoomHistoryLoading && showRoomJumpToLatest ? (
                      <div className="sticky bottom-3 z-10 mb-3 flex justify-center">
                        <Button type="button" size="sm" variant="secondary" onClick={scrollRoomHistoryToLatest}>
                          {t("localChat.page.jumpToLatest")}
                        </Button>
                      </div>
                    ) : null}
                    {isRoomHistoryLoading && roomMessages.length === 0 ? (
                      <div className="flex min-h-40 items-center justify-center text-sm text-[var(--text-secondary)]">
                        {t("localChat.page.loadingHistory")}
                      </div>
                    ) : (
                      <ConversationTranscript
                        messages={roomMessages}
                        projectId={projectId}
                        variant="chat"
                      />
                    )}
                  </div>

                  <div className={CHAT_PANEL_FOOTER_CLASS}>
                    <div>
                      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                        {t("localChat.page.postRoomMessage")}
                      </p>
                      <p className="mt-1 text-sm text-[var(--text-secondary)]">
                        {t("localChat.page.postRoomMessageDescription")}
                      </p>
                    </div>

                    <div className="mt-4 grid gap-3 md:grid-cols-[220px_minmax(0,1fr)]">
                      <SelectField
                        label={t("localChat.page.sender")}
                        value={actorKey}
                        onChange={(event) => setActorKey(event.target.value as LocalChatActorKey)}
                        options={senderOptions}
                      />
                      {actorKey === "custom" ? (
                        <TextField
                          label={t("localChat.page.customSenderName")}
                          value={customActorName}
                          onChange={(event) => setCustomActorName(event.target.value)}
                          placeholder={t("localChat.page.customSenderPlaceholder")}
                        />
                      ) : (
                        <div />
                      )}
                    </div>

                    <form
                      className="mt-4 space-y-3"
                      onSubmit={(event) => {
                        event.preventDefault();
                        if (sendRoomMessage.isPending) {
                          return;
                        }
                        sendRoomMessage.mutate(roomDraft);
                      }}
                    >
                      <label className="block">
                        <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">{t("localChat.page.roomMessage")}</span>
                        <textarea
                          value={roomDraft}
                          onChange={(event) => setRoomDraft(event.target.value)}
                          rows={4}
                          placeholder={t("localChat.page.roomMessagePlaceholder")}
                          className={TEXTAREA_CLASS}
                        />
                      </label>
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="text-sm text-[var(--danger-primary)]">
                          {sendRoomMessage.error instanceof Error ? sendRoomMessage.error.message : ""}
                        </div>
                        <Button
                          type="submit"
                          size="sm"
                          className="w-full justify-center sm:w-auto"
                          disabled={sendRoomMessage.isPending || roomDraft.trim().length === 0}
                        >
                          {sendRoomMessage.isPending ? t("localChat.page.sending") : t("localChat.page.sendRoomMessage")}
                        </Button>
                      </div>
                    </form>
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </Surface>
      </section>
    </ProjectWorkspaceShell>
  );
}
