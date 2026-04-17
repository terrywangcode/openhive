import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { SessionConversationCell } from "@/app/projects/[id]/sessions/session-conversation-cell";
import type { ConversationSessionListItem } from "@/types/api";

const longSession: ConversationSessionListItem = {
  session_id: "session-001",
  project_id: "proj-001",
  agent_id: "keeper:projects/xiaomi_auto_sentiment_monitor:very-long-agent-identifier-that-should-wrap",
  agent_role: "keeper",
  source: "web_direct",
  counterparty_id: "user-001",
  counterparty_name: "Xiaomi Auto Sentiment Monitor Conversation With A Very Long Counterparty Name",
  group_id: null,
  status: "active",
  message_count: 12,
  started_at: "2026-04-10T09:00:00Z",
  last_message_at: "2026-04-10T09:05:00Z",
  last_trace_id: "trace-001",
};

describe("SessionConversationCell", () => {
  it("wraps long conversation names and agent identifiers instead of truncating them", () => {
    render(<SessionConversationCell session={longSession} />);

    const counterparty = screen.getByText(/Xiaomi Auto Sentiment Monitor Conversation/i);
    const agentId = screen.getByText((content) => (
      content.includes("keeper:projects/xiaomi_auto_sentiment_monitor")
    ));

    expect(counterparty).toHaveClass("[overflow-wrap:anywhere]");
    expect(counterparty).not.toHaveClass("truncate");
    expect(agentId).toHaveClass("break-all");
    expect(agentId).not.toHaveClass("truncate");
  });
});
