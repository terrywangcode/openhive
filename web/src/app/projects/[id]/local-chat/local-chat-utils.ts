import type { ConversationSessionListItem, LocalChatRoomSummary } from "@/types/api";
import { translateDashboardText, type DashboardLanguageCode } from "@/lib/dashboard-language";

export type LocalChatActorKey = "operator" | "alice" | "bob" | "custom";

export type LocalChatActor = {
  key: Exclude<LocalChatActorKey, "custom">;
  label: string;
  senderId: string;
  senderName: string;
};

const LOCAL_CHAT_ACTOR_SENDER_NAMES = {
  operator: "Operator",
  alice: "Alice",
  bob: "Bob",
} as const;

export function getLocalChatActors(language: DashboardLanguageCode): readonly LocalChatActor[] {
  return [
    {
      key: "operator",
      label: translateDashboardText(language, "localChat.actor.operator"),
      senderId: "local:operator",
      senderName: LOCAL_CHAT_ACTOR_SENDER_NAMES.operator,
    },
    {
      key: "alice",
      label: translateDashboardText(language, "localChat.actor.alice"),
      senderId: "local:alice",
      senderName: LOCAL_CHAT_ACTOR_SENDER_NAMES.alice,
    },
    {
      key: "bob",
      label: translateDashboardText(language, "localChat.actor.bob"),
      senderId: "local:bob",
      senderName: LOCAL_CHAT_ACTOR_SENDER_NAMES.bob,
    },
  ] as const;
}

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

  const preset = getLocalChatActors(language).find((actor) => actor.key === actorKey);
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
