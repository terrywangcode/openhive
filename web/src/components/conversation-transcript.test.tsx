import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { ConversationTranscript } from "./conversation-transcript";
import type { ConversationMessageItem } from "@/types/api";

const messages: ConversationMessageItem[] = [
  {
    message_id: "msg-1",
    session_id: "sess-1",
    project_id: "proj-1",
    agent_id: "keeper:proj-1",
    run_id: "run-1",
    trace_id: "trace-1",
    role: "user",
    sender_id: "pm-1",
    sender_name: "Alice",
    content_text: "Create a scout for the customer group.",
    content_json: {},
    message_source_id: "om_1",
    created_at: "2026-04-01T08:00:00Z",
  },
  {
    message_id: "msg-2",
    session_id: "sess-1",
    project_id: "proj-1",
    agent_id: "keeper:proj-1",
    run_id: "run-2",
    trace_id: "trace-2",
    role: "assistant",
    sender_id: null,
    sender_name: "Keeper",
    content_text: "I can do that. Which channel should serve it?",
    content_json: {},
    message_source_id: null,
    created_at: "2026-04-01T08:00:05Z",
  },
];

describe("ConversationTranscript", () => {
  it("renders each message body", () => {
    render(<ConversationTranscript messages={messages} projectId="proj-1" />);

    expect(screen.getByText("Create a scout for the customer group.")).toBeInTheDocument();
    expect(screen.getByText("I can do that. Which channel should serve it?")).toBeInTheDocument();
  });

  it("renders sender names and trace ids", () => {
    render(<ConversationTranscript messages={messages} projectId="proj-1" />);

    expect(screen.getByText("Alice")).toBeInTheDocument();
    expect(screen.getByText("Keeper")).toBeInTheDocument();
    expect(screen.getByText(/trace trace-1/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /run run-1/i })).toHaveAttribute(
      "href",
      "/projects/proj-1/runs/run-1",
    );
  });

  it("can render a chat-style transcript with familiar left-right message grouping", () => {
    render(<ConversationTranscript messages={messages} projectId="proj-1" variant="chat" />);

    expect(screen.getByText("Create a scout for the customer group.").closest("article")).toHaveClass(
      "ml-auto",
    );
    expect(screen.getByText("I can do that. Which channel should serve it?").closest("article")).toHaveClass(
      "mr-auto",
    );
  });

  it("renders an empty state", () => {
    render(<ConversationTranscript messages={[]} projectId="proj-1" />);

    expect(screen.getByText("No messages in this session yet.")).toBeInTheDocument();
  });
});
