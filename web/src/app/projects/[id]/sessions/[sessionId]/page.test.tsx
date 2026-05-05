import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import SessionDetailPage from "./page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { AgentRunDetail, ConversationSessionDetail, ProjectDetail } from "@/types/api";

const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "proj-123", sessionId: "session-1" }),
  usePathname: () => "/projects/proj-123/sessions/session-1",
  useRouter: () => ({ push: pushMock }),
}));

const { projectsApi } = vi.hoisted(() => ({
  projectsApi: {
    get: vi.fn(),
    getSession: vi.fn(),
    listSessionMessages: vi.fn(),
    getRun: vi.fn(),
    postSessionMessage: vi.fn(),
    createKeeperSession: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  projectsApi,
}));

vi.mock("@/lib/sample-workspace-state", () => ({
  useSampleWorkspaceState: () => ({ sampleWorkspace: null }),
}));

const project: ProjectDetail = {
  project_id: "proj-123",
  project_name: "Sandbox Rollout",
  status: "active",
  pm_user_id: "pm-alice",
  created_at: "2026-04-16T10:00:00Z",
  agents: [
    {
      agent_id: "keeper:proj-123",
      agent_type: "keeper",
      status: "active",
      last_active: "2026-04-16T10:15:00Z",
      error_message: null,
    },
  ],
  scouts: [],
  recent_changes: [],
};

const session: ConversationSessionDetail = {
  session_id: "session-1",
  project_id: "proj-123",
  agent_id: "keeper:proj-123",
  agent_role: "keeper",
  source: "web_direct",
  counterparty_id: "pm-alice",
  counterparty_name: "Alice",
  group_id: null,
  status: "active",
  message_count: 2,
  started_at: "2026-04-16T10:00:00Z",
  last_message_at: "2026-04-16T10:10:00Z",
  last_trace_id: "trace-1",
  messages: [
    {
      message_id: "msg-1",
      session_id: "session-1",
      project_id: "proj-123",
      agent_id: "keeper:proj-123",
      role: "user",
      sender_name: "Alice",
      content_text: "Review this sandbox change.",
      created_at: "2026-04-16T10:00:00Z",
      trace_id: "trace-1",
      run_id: "run-1",
    },
    {
      message_id: "msg-2",
      session_id: "session-1",
      project_id: "proj-123",
      agent_id: "keeper:proj-123",
      role: "assistant",
      sender_name: "Keeper",
      content_text: "Here is the run summary.",
      created_at: "2026-04-16T10:01:00Z",
      trace_id: "trace-1",
      run_id: "run-1",
    },
  ],
};

const run: AgentRunDetail = {
  run_id: "run-1",
  trace_id: "trace-1",
  project_id: "proj-123",
  agent_id: "keeper:proj-123",
  role: "keeper",
  invocation_source: "human",
  sender_name: "Alice",
  status: "completed",
  llm_calls: 2,
  tool_calls: 1,
  total_input_tokens: 100,
  total_output_tokens: 50,
  duration_ms: 1200,
  started_at: "2026-04-16T10:00:00Z",
  finished_at: "2026-04-16T10:00:01Z",
  error_message: null,
  events: [],
  spans: [],
};

describe("SessionDetailPage", () => {
  beforeEach(() => {
    pushMock.mockReset();
    projectsApi.get.mockReset();
    projectsApi.getSession.mockReset();
    projectsApi.listSessionMessages.mockReset();
    projectsApi.getRun.mockReset();
    projectsApi.postSessionMessage.mockReset();
    projectsApi.createKeeperSession.mockReset();

    projectsApi.get.mockResolvedValue(project);
    projectsApi.getSession.mockResolvedValue(session);
    projectsApi.listSessionMessages.mockResolvedValue({
      session_id: "session-1",
      project_id: "proj-123",
      messages: session.messages,
      has_more_before: false,
    });
    projectsApi.getRun.mockResolvedValue(run);
    projectsApi.postSessionMessage.mockResolvedValue(session);
    projectsApi.createKeeperSession.mockResolvedValue(session);
  });

  it("keeps project workspace actions and linked run inspection visible on the session page", async () => {
    renderWithClient(<SessionDetailPage />);

    expect(await screen.findByRole("link", { name: "Back to Sessions" })).toHaveAttribute(
      "href",
      "/projects/proj-123/sessions",
    );
    expect(screen.getAllByRole("link", { name: "Runs" }).some((link) => link.getAttribute("href") === "/projects/proj-123/runs")).toBe(true);
    expect(screen.getAllByRole("link", { name: "Local Chat" }).some((link) => link.getAttribute("href") === "/projects/proj-123/local-chat")).toBe(true);
    expect(screen.getByText("session-1")).toBeInTheDocument();
    expect(screen.getAllByText("run-1").length).toBeGreaterThan(0);
    expect(
      screen.getAllByRole("link", { name: "Audit" })
        .some((link) => link.getAttribute("href") === "/audit?scope=project&projectId=proj-123"),
    ).toBe(true);
  });

  it("loads older session messages on upward scroll instead of rendering the full transcript at once", async () => {
    projectsApi.listSessionMessages.mockResolvedValueOnce({
      session_id: "session-1",
      project_id: "proj-123",
      messages: [session.messages[1]],
      has_more_before: true,
    });
    projectsApi.listSessionMessages.mockResolvedValueOnce({
      session_id: "session-1",
      project_id: "proj-123",
      messages: [session.messages[0]],
      has_more_before: false,
    });

    renderWithClient(<SessionDetailPage />);

    expect(await screen.findByText("Here is the run summary.")).toBeInTheDocument();
    expect(screen.queryByText("Review this sandbox change.")).not.toBeInTheDocument();

    fireEvent.scroll(screen.getByTestId("session-transcript-scroll-region"));

    expect(await screen.findByText("Review this sandbox change.")).toBeInTheDocument();
    expect(projectsApi.listSessionMessages).toHaveBeenNthCalledWith(
      2,
      "proj-123",
      "session-1",
      { beforeMessageId: "msg-2", limit: 40 },
    );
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
