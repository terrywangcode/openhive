import type { ConversationSessionListItem, LocalChatRoomSummary } from "@/types/api";
import { translateDashboardText, type DashboardLanguageCode } from "@/lib/dashboard-language";

export type LocalChatActorKey = "operator" | "alice" | "bob" | "custom";

export type LocalChatActor = {
  key: LocalChatActorKey;
  label: string;
  senderId: string;
  senderName: string;
};

export const LOCAL_CHAT_ACTORS: readonly LocalChatActor[] = [
  {
    key: "operator",
    label: "Operator",
    senderId: "local:operator",
    senderName: "Operator",
  },
  {
    key: "alice",
    label: "Alice",
    senderId: "local:alice",
    senderName: "Alice",
  },
  {
    key: "bob",
    label: "Bob",
    senderId: "local:bob",
    senderName: "Bob",
  },
] as const;

export function buildLocalActorId(senderName: string): string {
  const normalized = senderName
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return `local:${normalized || "participant"}`;
}

export function resolveLocalChatActor(
  actorKey: LocalChatActorKey,
  customActorName: string,
  language: DashboardLanguageCode = "en",
): { senderId: string; senderName: string } {
  if (actorKey === "custom") {
    const senderName = customActorName.trim();
    if (!senderName) {
      throw new Error(translateDashboardText(language, "localChat.errors.customActorNameRequired"));
    }
    return {
      senderId: buildLocalActorId(senderName),
      senderName,
    };
  }

  const preset = LOCAL_CHAT_ACTORS.find((actor) => actor.key === actorKey);
  if (!preset) {
    throw new Error(translateDashboardText(language, "localChat.errors.unknownActor"));
  }
  return {
    senderId: preset.senderId,
    senderName: preset.senderName,
  };
}

export function pickLatestSessionId(
  sessions: ConversationSessionListItem[],
  selectedSessionId: string | null,
): string | null {
  if (selectedSessionId && sessions.some((session) => session.session_id === selectedSessionId)) {
    return selectedSessionId;
  }
  return sessions[0]?.session_id ?? null;
}

export function pickLatestRoomId(
  rooms: LocalChatRoomSummary[],
  selectedRoomId: string | null,
): string | null {
  if (selectedRoomId && rooms.some((room) => room.room_id === selectedRoomId)) {
    return selectedRoomId;
  }
  return rooms[0]?.room_id ?? null;
}
