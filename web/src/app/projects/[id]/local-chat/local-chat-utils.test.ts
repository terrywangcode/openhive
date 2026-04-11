import { describe, expect, it } from "vitest";
import type { ConversationSessionListItem, LocalChatRoomSummary } from "@/types/api";
import {
  buildLocalActorId,
  pickLatestRoomId,
  pickLatestSessionId,
  resolveLocalChatActor,
} from "./local-chat-utils";

describe("local-chat-utils", () => {
  it("builds stable local actor ids from display names", () => {
    expect(buildLocalActorId("Research Partner")).toBe("local:research-partner");
    expect(buildLocalActorId("  ")).toBe("local:participant");
  });

  it("resolves preset and custom actor selections", () => {
    expect(resolveLocalChatActor("operator", "")).toEqual({
      senderId: "local:operator",
      senderName: "Operator",
    });
    expect(resolveLocalChatActor("custom", "Review Lead")).toEqual({
      senderId: "local:review-lead",
      senderName: "Review Lead",
    });
  });

  it("picks the selected or most recent room and session ids", () => {
    const sessions = [
      { session_id: "sess-2" },
      { session_id: "sess-1" },
    ] as unknown as ConversationSessionListItem[];
    const rooms = [
      { room_id: "room-2" },
      { room_id: "room-1" },
    ] as unknown as LocalChatRoomSummary[];

    expect(
      pickLatestSessionId(sessions, null),
    ).toBe("sess-2");
    expect(pickLatestRoomId(rooms, "room-1")).toBe("room-1");
  });
});
