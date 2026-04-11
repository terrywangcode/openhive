"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ConversationTranscript } from "@/components/conversation-transcript";
import { projectsApi } from "@/lib/api";
import {
  LOCAL_CHAT_ACTORS,
  type LocalChatActorKey,
  pickLatestRoomId,
  pickLatestSessionId,
  resolveLocalChatActor,
} from "./local-chat-utils";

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
        <div className="text-gray-500">Loading Local Chat…</div>
      </div>
    );
  }

  if (projectError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-red-600">Failed to load Local Chat.</div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div>
        <Link
          href={`/projects/${projectId}`}
          className="mb-2 inline-block text-sm text-gray-500 hover:text-gray-700"
        >
          ← Project
        </Link>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="text-xs font-medium uppercase tracking-[0.2em] text-gray-500">
              Zero-dependency preview path
            </div>
            <h1 className="mt-2 text-3xl font-semibold text-gray-900">Local Chat</h1>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-gray-600">
              Run one Keeper plus Scout loop for {project.project_name} entirely inside the dashboard.
              Add Feishu later only if you need real external messaging.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              href={`/projects/${projectId}/sessions`}
              className="rounded-md border border-gray-300 px-3 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50"
            >
              Session Archive
            </Link>
            <Link
              href={`/projects/${projectId}/settings`}
              className="rounded-md border border-gray-300 px-3 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50"
            >
              Feishu Settings
            </Link>
          </div>
        </div>
      </div>

      <section className="rounded-2xl border border-emerald-200 bg-emerald-50/80 p-5">
        <h2 className="text-lg font-semibold text-emerald-950">Start here before external IM</h2>
        <p className="mt-2 text-sm leading-6 text-emerald-900">
          Local Chat is the recommended evaluation path for public preview. Use Keeper DM to plan the work,
          open a Scout room to simulate group collaboration, and keep Feishu as an optional expansion path.
        </p>
      </section>

      <div className="grid gap-6 xl:grid-cols-2">
        <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-gray-900">Keeper DM</h2>
              <p className="mt-1 text-sm text-gray-600">
                Send dashboard-native messages to Keeper without pairing a Feishu account.
              </p>
            </div>
            {activeKeeperSessionId && (
              <Link
                href={`/projects/${projectId}/sessions/${activeKeeperSessionId}`}
                className="rounded-md border border-gray-300 px-3 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50"
              >
                Open session detail
              </Link>
            )}
          </div>

          {keeperSessions.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-2">
              {keeperSessions.map((session) => (
                <button
                  key={session.session_id}
                  type="button"
                  onClick={() => setSelectedKeeperSessionId(session.session_id)}
                  className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                    session.session_id === activeKeeperSessionId
                      ? "border-gray-900 bg-gray-900 text-white"
                      : "border-gray-300 bg-gray-50 text-gray-700 hover:border-gray-400 hover:bg-gray-100"
                  }`}
                >
                  {new Date(session.last_message_at).toLocaleDateString()} · {session.message_count} msgs
                </button>
              ))}
            </div>
          )}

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
            <textarea
              value={keeperDraft}
              onChange={(event) => setKeeperDraft(event.target.value)}
              rows={4}
              placeholder="Ask Keeper what to evaluate, which Scout room to create, or how to inspect a run."
              className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="text-sm text-red-600">
                {sendKeeperMessage.error instanceof Error ? sendKeeperMessage.error.message : ""}
              </div>
              <button
                type="submit"
                disabled={sendKeeperMessage.isPending || keeperDraft.trim().length === 0}
                className="rounded-xl bg-gray-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-gray-800 disabled:cursor-not-allowed disabled:bg-gray-300"
              >
                {sendKeeperMessage.isPending
                  ? "Sending…"
                  : activeKeeperSessionId
                    ? "Send to Keeper"
                    : "Start Keeper chat"}
              </button>
            </div>
          </form>

          <div className="mt-5">
            <ConversationTranscript messages={keeperSession?.messages ?? []} projectId={projectId} />
          </div>
        </section>

        <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-gray-900">Scout Rooms</h2>
              <p className="mt-1 text-sm text-gray-600">
                Create local collaboration rooms with explicit sender identity so Scout can react without any external accounts.
              </p>
            </div>
            {activeRoom?.transcript_session_id && (
              <Link
                href={`/projects/${projectId}/sessions/${activeRoom.transcript_session_id}`}
                className="rounded-md border border-gray-300 px-3 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50"
              >
                Open session detail
              </Link>
            )}
          </div>

          <form
            className="mt-4 rounded-2xl border border-gray-200 bg-gray-50 p-4"
            onSubmit={(event) => {
              event.preventDefault();
              if (createRoom.isPending) {
                return;
              }
              createRoom.mutate();
            }}
          >
            <div className="grid gap-3">
              <label className="space-y-1">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Room name</span>
                <input
                  value={newRoomName}
                  onChange={(event) => setNewRoomName(event.target.value)}
                  placeholder="Launch feedback"
                  className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
                />
              </label>
              <label className="space-y-1">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Scout role (optional)</span>
                <textarea
                  value={newRoomDescription}
                  onChange={(event) => setNewRoomDescription(event.target.value)}
                  rows={2}
                  placeholder="Track launch feedback and separate onboarding friction from channel requests."
                  className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
                />
              </label>
            </div>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
              <div className="text-sm text-red-600">
                {createRoom.error instanceof Error ? createRoom.error.message : ""}
              </div>
              <button
                type="submit"
                disabled={createRoom.isPending || newRoomName.trim().length === 0}
                className="rounded-xl bg-gray-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-gray-800 disabled:cursor-not-allowed disabled:bg-gray-300"
              >
                {createRoom.isPending ? "Creating…" : "Create Scout room"}
              </button>
            </div>
          </form>

          {rooms.length === 0 ? (
            <div className="mt-5 rounded-2xl border border-dashed border-gray-300 bg-white p-8 text-center">
              <div className="text-4xl">💬</div>
              <p className="mt-3 font-medium text-gray-700">No Scout rooms yet</p>
              <p className="mt-1 text-sm text-gray-500">
                Create a room, pick a sender identity, and Scout will keep the whole transcript in one local flow.
              </p>
            </div>
          ) : (
            <>
              <div className="mt-5 flex flex-wrap gap-2">
                {rooms.map((room) => (
                  <button
                    key={room.room_id}
                    type="button"
                    onClick={() => setSelectedRoomId(room.room_id)}
                    className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                      room.room_id === activeRoomId
                        ? "border-gray-900 bg-gray-900 text-white"
                        : "border-gray-300 bg-gray-50 text-gray-700 hover:border-gray-400 hover:bg-gray-100"
                    }`}
                  >
                    {room.room_name}
                  </button>
                ))}
              </div>

              {activeRoom && (
                <div className="mt-5 space-y-4">
                  <div className="rounded-2xl border border-gray-200 bg-gray-50 p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="text-xs font-medium uppercase tracking-wide text-gray-500">
                          Active room
                        </div>
                        <h3 className="mt-1 text-base font-semibold text-gray-900">{activeRoom.room_name}</h3>
                        <p className="mt-1 text-sm text-gray-600">
                          Scout agent {activeRoom.scout_agent_id} keeps this room on the same transcript flow.
                        </p>
                      </div>
                      <div className="text-right text-xs text-gray-500">
                        <div>{activeRoom.message_count ?? 0} messages</div>
                        <div>
                          Latest trace {activeRoom.last_trace_id ?? "pending"}
                        </div>
                      </div>
                    </div>
                  </div>

                  <ConversationTranscript messages={activeRoom.messages ?? []} projectId={projectId} />

                  <form
                    className="rounded-2xl border border-gray-200 bg-gray-50 p-4"
                    onSubmit={(event) => {
                      event.preventDefault();
                      if (sendRoomMessage.isPending) {
                        return;
                      }
                      sendRoomMessage.mutate(roomDraft);
                    }}
                  >
                    <div className="grid gap-3 md:grid-cols-[220px_minmax(0,1fr)]">
                      <label className="space-y-1">
                        <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Sender</span>
                        <select
                          value={actorKey}
                          onChange={(event) => setActorKey(event.target.value as LocalChatActorKey)}
                          className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
                        >
                          {LOCAL_CHAT_ACTORS.map((actor) => (
                            <option key={actor.key} value={actor.key}>
                              {actor.label}
                            </option>
                          ))}
                          <option value="custom">Custom name</option>
                        </select>
                      </label>
                      {actorKey === "custom" && (
                        <label className="space-y-1">
                          <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Custom sender name</span>
                          <input
                            value={customActorName}
                            onChange={(event) => setCustomActorName(event.target.value)}
                            placeholder="Research Partner"
                            className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
                          />
                        </label>
                      )}
                    </div>
                    <textarea
                      value={roomDraft}
                      onChange={(event) => setRoomDraft(event.target.value)}
                      rows={4}
                      placeholder="Post a room message for Scout to analyze or coordinate around."
                      className="mt-3 w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
                    />
                    <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                      <div className="text-sm text-red-600">
                        {sendRoomMessage.error instanceof Error ? sendRoomMessage.error.message : ""}
                      </div>
                      <button
                        type="submit"
                        disabled={sendRoomMessage.isPending || roomDraft.trim().length === 0}
                        className="rounded-xl bg-gray-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-gray-800 disabled:cursor-not-allowed disabled:bg-gray-300"
                      >
                        {sendRoomMessage.isPending ? "Sending…" : "Send room message"}
                      </button>
                    </div>
                  </form>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}
