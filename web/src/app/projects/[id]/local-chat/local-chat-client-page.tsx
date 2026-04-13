"use client";

import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ConversationTranscript } from "@/components/conversation-transcript";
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
import {
  LOCAL_CHAT_ACTORS,
  type LocalChatActorKey,
  pickLatestRoomId,
  pickLatestSessionId,
  resolveLocalChatActor,
} from "./local-chat-utils";

const TEXTAREA_CLASS =
  "w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3.5 py-3 text-sm text-[var(--text-primary)] transition outline-none hover:border-[var(--border-strong)] focus:border-[var(--border-strong)] focus:bg-[#fbfbf9] focus:shadow-[0_0_0_3px_rgba(17,23,20,0.04)]";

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
  const [roomDraft, setRoomDraft] = useState("");
  const [actorKey, setActorKey] = useState<LocalChatActorKey>("operator");
  const [customActorName, setCustomActorName] = useState("");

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
  });

  const activeKeeperSessionId = useMemo(
    () => pickLatestSessionId(keeperSessions, selectedKeeperSessionId),
    [keeperSessions, selectedKeeperSessionId],
  );

  const { data: keeperSession } = useQuery({
    queryKey: ["local-chat-keeper-session", projectId, activeKeeperSessionId],
    queryFn: () => projectsApi.getSession(projectId, activeKeeperSessionId as string),
    enabled: Boolean(activeKeeperSessionId),
  });

  const { data: rooms = [] } = useQuery({
    queryKey: ["local-chat-rooms", projectId],
    queryFn: () => projectsApi.listLocalChatRooms(projectId),
  });

  const activeRoomId = useMemo(
    () => pickLatestRoomId(rooms, selectedRoomId),
    [rooms, selectedRoomId],
  );

  const { data: activeRoom } = useQuery({
    queryKey: ["local-chat-room", projectId, activeRoomId],
    queryFn: () => projectsApi.getLocalChatRoom(projectId, activeRoomId as string),
    enabled: Boolean(activeRoomId),
  });

  const sendKeeperMessage = useMutation({
    mutationFn: async (contentText: string) => {
      const trimmed = contentText.trim();
      if (!trimmed) {
        throw new Error("Enter a message for Keeper.");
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
      queryClient.setQueryData(["local-chat-keeper-session", projectId, session.session_id], session);
      await queryClient.invalidateQueries({ queryKey: ["local-chat-keeper-sessions", projectId] });
    },
  });

  const createRoom = useMutation({
    mutationFn: async () => {
      const roomName = newRoomName.trim();
      if (!roomName) {
        throw new Error("Enter a room name before creating a Scout room.");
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
      queryClient.setQueryData(["local-chat-room", projectId, room.room_id], room);
      await queryClient.invalidateQueries({ queryKey: ["local-chat-rooms", projectId] });
    },
  });

  const sendRoomMessage = useMutation({
    mutationFn: async (contentText: string) => {
      if (!activeRoomId) {
        throw new Error("Create or select a Scout room first.");
      }
      const trimmed = contentText.trim();
      if (!trimmed) {
        throw new Error("Enter a room message before sending.");
      }
      const actor = resolveLocalChatActor(actorKey, customActorName);
      return projectsApi.postLocalChatRoomMessage(projectId, activeRoomId, {
        sender_id: actor.senderId,
        sender_name: actor.senderName,
        content_text: trimmed,
      });
    },
    onSuccess: async (room) => {
      setRoomDraft("");
      queryClient.setQueryData(["local-chat-room", projectId, room.room_id], room);
      await queryClient.invalidateQueries({ queryKey: ["local-chat-rooms", projectId] });
    },
  });

  if (projectPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">Loading Local Chat...</div>
      </div>
    );
  }

  if (projectError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">Failed to load Local Chat.</div>
      </div>
    );
  }

  const activeRoomCount = rooms.length;
  const keeperMessageCount = keeperSession?.messages.length ?? 0;
  const senderOptions = [
    ...LOCAL_CHAT_ACTORS.map((actor) => ({
      value: actor.key,
      label: actor.label,
    })),
    { value: "custom", label: "Custom name" },
  ];

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle="Run Keeper and Scout conversations inside the dashboard before enabling connected channels."
      actions={(
        <>
          <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle">Session Archive</ActionLink>
          <ActionLink href={`/projects/${projectId}/settings`} variant="subtle">Project Settings</ActionLink>
        </>
      )}
    >
      <Surface tone="tint" className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              Local workflow
            </p>
            <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">Local Chat</h2>
            <p className="mt-1 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
              Start with Keeper DM, open Scout rooms, and validate the project setup inside the dashboard
              before turning on any connected channel.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone="neutral">{keeperSessions.length} Keeper session{keeperSessions.length === 1 ? "" : "s"}</Chip>
            <Chip tone="neutral">{activeRoomCount} Scout room{activeRoomCount === 1 ? "" : "s"}</Chip>
          </div>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          <Surface tone="muted" padding="compact" className="space-y-2 shadow-none">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Keeper DM</p>
            <p className="text-sm font-semibold text-[var(--text-primary)]">Plan the work first</p>
            <p className="text-xs leading-5 text-[var(--text-secondary)]">Use Keeper to frame the task, then open a Scout room only when the work needs shared context.</p>
          </Surface>
          <Surface tone="muted" padding="compact" className="space-y-2 shadow-none">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Scout Rooms</p>
            <p className="text-sm font-semibold text-[var(--text-primary)]">Simulate shared context</p>
            <p className="text-xs leading-5 text-[var(--text-secondary)]">Post messages with explicit sender identity so Scout behavior can be validated before channel routing goes live.</p>
          </Surface>
          <Surface tone="muted" padding="compact" className="space-y-2 shadow-none">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Next Step</p>
            <p className="text-sm font-semibold text-[var(--text-primary)]">Open project settings</p>
            <p className="text-xs leading-5 text-[var(--text-secondary)]">Once the local setup looks right, move to Project Settings and configure connected channels.</p>
          </Surface>
        </div>
      </Surface>

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Surface className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Keeper DM</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Send direct messages to Keeper without pairing an external account.
              </p>
            </div>
            {activeKeeperSessionId ? (
              <ActionLink href={`/projects/${projectId}/sessions/${activeKeeperSessionId}`} variant="subtle">
                Open session detail
              </ActionLink>
            ) : null}
          </div>

          {keeperSessions.length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {keeperSessions.map((session) => (
                <SessionPill
                  key={session.session_id}
                  active={session.session_id === activeKeeperSessionId}
                  onClick={() => setSelectedKeeperSessionId(session.session_id)}
                >
                  {`${new Date(session.last_message_at).toLocaleDateString()} · ${session.message_count} msg${session.message_count === 1 ? "" : "s"}`}
                </SessionPill>
              ))}
            </div>
          ) : null}

          <form
            className="space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              if (sendKeeperMessage.isPending) {
                return;
              }
              sendKeeperMessage.mutate(keeperDraft);
            }}
          >
            <label className="block">
              <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">Message to Keeper</span>
              <textarea
                value={keeperDraft}
                onChange={(event) => setKeeperDraft(event.target.value)}
                rows={4}
                placeholder="Ask Keeper what to evaluate, which Scout room to create, or how to inspect a run."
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
                disabled={sendKeeperMessage.isPending || keeperDraft.trim().length === 0}
              >
                {sendKeeperMessage.isPending
                  ? "Sending..."
                  : activeKeeperSessionId
                    ? "Send to Keeper"
                    : "Start Keeper Chat"}
              </Button>
            </div>
          </form>

          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Transcript</p>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  Review the current Keeper thread without leaving the project.
                </p>
              </div>
              <Chip tone="neutral">{keeperMessageCount} message{keeperMessageCount === 1 ? "" : "s"}</Chip>
            </div>
            <ConversationTranscript messages={keeperSession?.messages ?? []} projectId={projectId} />
          </div>
        </Surface>

        <Surface className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Scout Rooms</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Create local collaboration rooms with explicit sender identity so Scout can react before channel routing is enabled.
              </p>
            </div>
            {activeRoom?.transcript_session_id ? (
              <ActionLink href={`/projects/${projectId}/sessions/${activeRoom.transcript_session_id}`} variant="subtle">
                Open session detail
              </ActionLink>
            ) : null}
          </div>

          <Surface tone="muted" padding="compact" className="space-y-4 shadow-none">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">New room</p>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  Define the room name and optional Scout role before creating a local room.
                </p>
              </div>
              <Chip tone="neutral">Local only</Chip>
            </div>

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
                label="Room name"
                value={newRoomName}
                onChange={(event) => setNewRoomName(event.target.value)}
                placeholder="Operations review"
              />
              <label className="block">
                <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">Scout role (optional)</span>
                <textarea
                  value={newRoomDescription}
                  onChange={(event) => setNewRoomDescription(event.target.value)}
                  rows={2}
                  placeholder="Coordinate a scoped workflow, record assumptions, and capture the next actions for this room."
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
                  disabled={createRoom.isPending || newRoomName.trim().length === 0}
                >
                  {createRoom.isPending ? "Creating..." : "Create Scout Room"}
                </Button>
              </div>
            </form>
          </Surface>

          {rooms.length === 0 ? (
            <EmptyState
              title="No Scout rooms yet"
              description="Create a room, pick a sender identity, and Scout will keep the whole transcript in one local flow."
            />
          ) : (
            <div className="space-y-4">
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
                <>
                  <Surface tone="muted" padding="compact" className="shadow-none">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                          Active room
                        </p>
                        <h3 className="mt-1 text-base font-semibold text-[var(--text-primary)]">{activeRoom.room_name}</h3>
                        <p className="mt-1 text-sm text-[var(--text-secondary)]">
                          Scout agent {activeRoom.scout_agent_id} handles this room on the same transcript flow.
                        </p>
                      </div>
                      <div className="text-right text-xs text-[var(--text-secondary)]">
                        <div>{activeRoom.message_count ?? 0} messages</div>
                        <div>Latest trace {activeRoom.last_trace_id ?? "pending"}</div>
                      </div>
                    </div>
                  </Surface>

                  <ConversationTranscript messages={activeRoom.messages ?? []} projectId={projectId} />

                  <Surface tone="muted" padding="compact" className="space-y-4 shadow-none">
                    <div>
                      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                        Post a room message
                      </p>
                      <p className="mt-1 text-sm text-[var(--text-secondary)]">
                        Choose the sender identity, then post the next local room message for Scout.
                      </p>
                    </div>

                    <div className="grid gap-3 md:grid-cols-[220px_minmax(0,1fr)]">
                      <SelectField
                        label="Sender"
                        value={actorKey}
                        onChange={(event) => setActorKey(event.target.value as LocalChatActorKey)}
                        options={senderOptions}
                      />
                      {actorKey === "custom" ? (
                        <TextField
                          label="Custom sender name"
                          value={customActorName}
                          onChange={(event) => setCustomActorName(event.target.value)}
                          placeholder="Research Partner"
                        />
                      ) : (
                        <div />
                      )}
                    </div>

                    <form
                      className="space-y-3"
                      onSubmit={(event) => {
                        event.preventDefault();
                        if (sendRoomMessage.isPending) {
                          return;
                        }
                        sendRoomMessage.mutate(roomDraft);
                      }}
                    >
                      <label className="block">
                        <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">Room message</span>
                        <textarea
                          value={roomDraft}
                          onChange={(event) => setRoomDraft(event.target.value)}
                          rows={4}
                          placeholder="Post a room message for Scout to analyze or coordinate around."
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
                          disabled={sendRoomMessage.isPending || roomDraft.trim().length === 0}
                        >
                          {sendRoomMessage.isPending ? "Sending..." : "Send Room Message"}
                        </Button>
                      </div>
                    </form>
                  </Surface>
                </>
              ) : null}
            </div>
          )}
        </Surface>
      </section>
    </ProjectWorkspaceShell>
  );
}
