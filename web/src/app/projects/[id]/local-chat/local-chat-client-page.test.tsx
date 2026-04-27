import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import LocalChatClientPage from "./local-chat-client-page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type {
  ConversationSessionDetail,
  ConversationSessionListItem,
  LocalChatRoomDetail,
  LocalChatRoomSummary,
  ProjectDetail,
} from "@/types/api";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "proj-123" }),
  usePathname: () => "/projects/proj-123/local-chat",
}));

const { projectsApi } = vi.hoisted(() => ({
  projectsApi: {
    get: vi.fn(),
    listSessions: vi.fn(),
    getSession: vi.fn(),
    listSessionMessages: vi.fn(),
    listLocalChatRooms: vi.fn(),
    getLocalChatRoom: vi.fn(),
    postSessionMessage: vi.fn(),
    createKeeperSession: vi.fn(),
    createLocalChatRoom: vi.fn(),
    postLocalChatRoomMessage: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  projectsApi,
}));

const project: ProjectDetail = {
  project_id: "proj-123",
  project_name: "Xiaomi Auto Sentiment Monitor",
  status: "active",
  pm_user_id: "pm_bob",
  created_at: "2026-04-01T09:00:00Z",
  agents: [
    {
      agent_id: "keeper:proj-123",
      agent_type: "keeper",
      status: "active",
      last_active: "2026-04-22T10:00:00Z",
      error_message: null,
    },
  ],
  scouts: [],
  recent_changes: [],
};

const keeperSessionSummary: ConversationSessionListItem = {
  session_id: "sess-1",
  project_id: "proj-123",
  agent_id: "keeper:proj-123",
  agent_role: "keeper",
  source: "web_direct",
  counterparty_id: "pm_bob",
  counterparty_name: "pm_bob",
  group_id: null,
  status: "active",
  message_count: 2,
  started_at: "2026-04-22T10:00:00Z",
  last_message_at: "2026-04-22T10:03:00Z",
  last_trace_id: "trace-1",
};

const keeperSessionDetail: ConversationSessionDetail = {
  ...keeperSessionSummary,
  messages: [
    {
      message_id: "msg-1",
      session_id: "sess-1",
      project_id: "proj-123",
      agent_id: "keeper:proj-123",
      role: "user",
      sender_name: "pm_bob",
      content_text: "How is it going?",
      created_at: "2026-04-22T10:00:00Z",
      trace_id: "trace-1",
      run_id: "run-1",
    },
    {
      message_id: "msg-2",
      session_id: "sess-1",
      project_id: "proj-123",
      agent_id: "keeper:proj-123",
      role: "assistant",
      sender_name: "Keeper",
      content_text: "Project status update.",
      created_at: "2026-04-22T10:03:00Z",
      trace_id: "trace-1",
      run_id: "run-1",
    },
  ],
};

const rooms: LocalChatRoomSummary[] = [];
const activeRoomSummary: LocalChatRoomSummary = {
  room_id: "room-1",
  project_id: "proj-123",
  room_name: "Operations review",
  scout_agent_id: "scout:proj-123:ops",
  transcript_session_id: "sess-room-1",
  message_count: 2,
  last_trace_id: "trace-room-1",
  last_message_at: "2026-04-22T10:06:00Z",
  created_at: "2026-04-22T10:04:00Z",
};

const activeRoomDetail: LocalChatRoomDetail = {
  ...activeRoomSummary,
  created_at: "2026-04-22T10:04:00Z",
  messages: [
    {
      message_id: "room-msg-1",
      session_id: "sess-room-1",
      project_id: "proj-123",
      agent_id: "scout:proj-123:ops",
      role: "user",
      sender_name: "Operator",
      content_text: "Room kickoff",
      created_at: "2026-04-22T10:04:00Z",
      trace_id: "trace-room-1",
      run_id: "run-room-1",
    },
    {
      message_id: "room-msg-2",
      session_id: "sess-room-1",
      project_id: "proj-123",
      agent_id: "scout:proj-123:ops",
      role: "assistant",
      sender_name: "Scout",
      content_text: "Ready to coordinate.",
      created_at: "2026-04-22T10:06:00Z",
      trace_id: "trace-room-1",
      run_id: "run-room-1",
    },
  ],
};

describe("LocalChatClientPage", () => {
  beforeEach(() => {
    projectsApi.get.mockReset();
    projectsApi.listSessions.mockReset();
    projectsApi.getSession.mockReset();
    projectsApi.listSessionMessages.mockReset();
    projectsApi.listLocalChatRooms.mockReset();
    projectsApi.getLocalChatRoom.mockReset();
    projectsApi.postSessionMessage.mockReset();
    projectsApi.createKeeperSession.mockReset();
    projectsApi.createLocalChatRoom.mockReset();
    projectsApi.postLocalChatRoomMessage.mockReset();

    projectsApi.get.mockResolvedValue(project);
    projectsApi.listSessions.mockResolvedValue([keeperSessionSummary]);
    projectsApi.getSession.mockResolvedValue(keeperSessionDetail);
    projectsApi.listSessionMessages.mockResolvedValue({
      session_id: "sess-1",
      project_id: "proj-123",
      messages: keeperSessionDetail.messages,
      has_more_before: false,
    });
    projectsApi.listLocalChatRooms.mockResolvedValue(rooms);
    projectsApi.getLocalChatRoom.mockResolvedValue(null);
  });



  it("shows an archived inspection state without starting chat queries", async () => {
    projectsApi.get.mockResolvedValue({
      ...project,
      status: "archived",
    });

    renderWithClient(<LocalChatClientPage />);

    expect(await screen.findByRole("heading", { name: "Archived project inspection only" })).toBeInTheDocument();
    expect(screen.getByText("Local Chat is unavailable for archived projects")).toBeInTheDocument();
    expect(projectsApi.listSessions).not.toHaveBeenCalled();
    expect(projectsApi.listLocalChatRooms).not.toHaveBeenCalled();
  });

  it("puts the transcript before the keeper composer so replies stay close to the latest context", async () => {
    renderWithClient(<LocalChatClientPage />);

    const transcriptLabel = await screen.findByText("Transcript");
    const latestReply = await screen.findByText("Project status update.");
    const composerDescription = screen.getByText(
      "Reply from the latest Keeper context without scrolling away from the conversation.",
    );

    expect(transcriptLabel.compareDocumentPosition(composerDescription) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(latestReply.closest("article")).toHaveClass("mr-auto");
    expect(latestReply.closest("div.overflow-y-auto")).not.toBeNull();
    expect(composerDescription.closest("div.sticky")).toHaveClass("bottom-0");
    expect(screen.queryByText("Plan the work first")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open session detail" })).toHaveAttribute(
      "href",
      "/projects/proj-123/sessions/sess-1",
    );
  });

  it("loads older Keeper messages automatically when the transcript scroll reaches the top", async () => {
    projectsApi.listSessionMessages.mockResolvedValueOnce({
      session_id: "sess-1",
      project_id: "proj-123",
      messages: [keeperSessionDetail.messages[1]],
      has_more_before: true,
    });
    projectsApi.listSessionMessages.mockResolvedValueOnce({
      session_id: "sess-1",
      project_id: "proj-123",
      messages: [keeperSessionDetail.messages[0]],
      has_more_before: false,
    });

    renderWithClient(<LocalChatClientPage />);

    expect(await screen.findByText("Project status update.")).toBeInTheDocument();
    expect(screen.queryByText("How is it going?")).not.toBeInTheDocument();

    fireEvent.scroll(screen.getByTestId("keeper-transcript-scroll-region"));

    expect(await screen.findByText("How is it going?")).toBeInTheDocument();
    expect(projectsApi.listSessionMessages).toHaveBeenNthCalledWith(
      2,
      "proj-123",
      "sess-1",
      { beforeMessageId: "msg-2", limit: 40 },
    );
  });

  it("collapses the room setup guide once Scout rooms already exist and expands it on demand", async () => {
    projectsApi.listLocalChatRooms.mockResolvedValue([activeRoomSummary]);
    projectsApi.getLocalChatRoom.mockResolvedValue(activeRoomDetail);

    renderWithClient(<LocalChatClientPage />);

    expect((await screen.findAllByText("Operations review")).length).toBeGreaterThan(0);
    expect(screen.queryByText("Start with Keeper DM, open Scout rooms, and validate the local workflow before turning on connected channels.")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New Scout room" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Room name")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "New Scout room" }));

    expect(await screen.findByLabelText("Room name")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hide setup" })).toBeInTheDocument();
  });
});

function renderWithClient(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <DashboardLanguageProvider>{ui}</DashboardLanguageProvider>
    </QueryClientProvider>,
  );
}
