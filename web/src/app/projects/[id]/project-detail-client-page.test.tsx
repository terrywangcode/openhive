import { describe, expect, it, beforeEach, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import {
  MobileReviewQueueList,
  MobileScoutsList,
  default as ProjectDetailPage,
  partitionReviewCandidates,
  ProjectAgentCard,
  ReviewQueueActionCell,
  ReviewQueueDetailPanel,
  ScoutGroupCell,
  ScoutSkillsCell,
} from "./project-detail-client-page";
import type {
  AgentStatus,
  ChangeRecord,
  InstalledSkillAssignmentInfo,
  PostRunReviewCandidate,
  PostRunReviewQueueSummary,
  ProjectDetail,
  ScoutInfo,
} from "@/types/api";

const reactQueryMocks = vi.hoisted(() => ({
  invalidateQueries: vi.fn(),
  useMutation: vi.fn(),
  useQuery: vi.fn(),
}));

vi.mock("@tanstack/react-query", () => ({
  useMutation: reactQueryMocks.useMutation,
  useQuery: reactQueryMocks.useQuery,
  useQueryClient: () => ({
    invalidateQueries: reactQueryMocks.invalidateQueries,
  }),
}));

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "proj-001" }),
  usePathname: () => "/projects/proj-001",
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    refresh: vi.fn(),
    prefetch: vi.fn(),
  }),
  useSearchParams: () => new URLSearchParams(""),
}));

vi.mock("@/lib/e2e-mocks", () => ({
  useE2eMocks: () => null,
}));

vi.mock("@/lib/sample-workspace-state", () => ({
  useSampleWorkspaceState: () => ({ sampleWorkspace: null }),
}));

const scout: ScoutInfo = {
  agent_id: "scout:operations-review:very-long-identifier",
  channel_id: "channel-001",
  group_id: "oc_very_long_group_identifier_for_wrapping_checks",
  group_name: "Open Workspace Operations Review - Extended Coordination And Runbook Verification",
  group_type: "client",
  role_description: "Coordinate longer-running operations reviews, summarize outstanding items, and keep the workflow aligned across the full transcript.",
  status: "active",
  installed_skills: [
    "intent-classifier",
    "workflow-summarizer",
    "handoff-recommendations",
  ],
  installed_skill_assignments: [
    { name: "intent-classifier", version: "1.0.0", source: "builtin" },
    { name: "workflow-summarizer", version: "2.1.0", source: "project-local" },
    { name: "handoff-recommendations", version: "3.0.0", source: "builtin" },
  ],
  created_at: "2026-04-15T00:00:00Z",
};

const durableFactCandidate: PostRunReviewCandidate = {
  candidate_id: "candidate-001",
  project_id: "proj-001",
  agent_id: "keeper:proj-001",
  run_id: "run-001",
  trace_id: "trace-001",
  candidate_type: "durable_fact",
  status: "pending",
  state_classification: "runtime_continuity",
  summary: "Remember that the PM wants a Friday noon digest.",
  rationale: "The PM repeated the preference in the completed run and asked the agent to remember it.",
  evidence_refs: [
    {
      ref_type: "run_event",
      ref_id: "run-001:input",
      label: "user prompt",
      excerpt: "Please remember to send the weekly digest before Friday noon.",
    },
  ],
  target_surface: "project_memory",
  confidence: 0.72,
  source_message_count: 2,
  source_tool_result_count: 1,
  review_count: 0,
  last_reviewed_at: null,
  expires_at: "2026-04-25T09:00:00Z",
  expired_at: null,
  detail_payload: {
    payload_type: "durable_fact",
    suggested_destination: "MEMORY.md",
    fact_category: "operator_preference",
    promotion_risk: "low",
  },
  detail_payload_ref: null,
  created_at: "2026-04-15T09:00:00Z",
};

const continuityNoteCandidate: PostRunReviewCandidate = {
  ...durableFactCandidate,
  candidate_id: "candidate-note",
  candidate_type: "continuity_note",
  summary: "Keep the short handoff note in runtime continuity state.",
  target_surface: "runtime_continuity",
  detail_payload: {
    payload_type: "continuity_note",
    note_class: "handoff",
  },
};

const secondContinuityNoteCandidate: PostRunReviewCandidate = {
  ...continuityNoteCandidate,
  candidate_id: "candidate-note-2",
  summary: "Carry forward the unresolved handoff checklist into the next run.",
  rationale: "The run ended before the operator finished the checklist.",
  evidence_refs: [
    {
      ref_type: "run_event",
      ref_id: "run-002:output",
      label: "handoff summary",
      excerpt: "Unresolved checklist: confirm rollout window and owner.",
    },
  ],
};

const installedSkillPatchCandidate: PostRunReviewCandidate = {
  ...durableFactCandidate,
  candidate_id: "candidate-skill",
  candidate_type: "installed_skill_patch",
  target_surface: "installed_local_copy",
  detail_payload: {
    payload_type: "installed_skill_patch",
    target_agent_id: "keeper:proj-001",
    skill_name: "benchmark-brief-reader",
    local_path: "agents/keeper__proj-001/skills/benchmark-brief-reader",
    patch_preview: "{\"files\":[{\"path\":\"SKILL.md\",\"replacements\":[{\"old\":\"a\",\"new\":\"b\"}]}]}",
  },
};

const keeper: AgentStatus = {
  agent_id: "keeper:xiaomi_auto_sentiment_monitor",
  agent_type: "keeper",
  status: "active",
  last_active: null,
  error_message: null,
};

const keeperAssignments: InstalledSkillAssignmentInfo[] = [
  { name: "project-planner", version: "1.3.0", source: "builtin" },
  { name: "route-review", version: "0.9.0", source: "project-local" },
];

const manyKeeperAssignments: InstalledSkillAssignmentInfo[] = Array.from({ length: 120 }, (_, index) => ({
  name: `skill-${String(index + 1).padStart(3, "0")}`,
  version: `1.0.${index + 1}`,
  source: index % 5 === 0 ? "project-local" : "builtin",
}));

function renderWithDashboardLanguage(ui: React.ReactElement) {
  return render(<DashboardLanguageProvider>{ui}</DashboardLanguageProvider>);
}

beforeEach(() => {
  reactQueryMocks.useQuery.mockReset();
  reactQueryMocks.useMutation.mockReset();
  reactQueryMocks.invalidateQueries.mockReset();
  reactQueryMocks.useMutation.mockImplementation(() => ({
    mutate: vi.fn(),
    isPending: false,
  }));
});

describe("ScoutGroupCell", () => {
  it("wraps long group names and role descriptions instead of truncating them", () => {
    renderWithDashboardLanguage(<ScoutGroupCell scout={scout} />);

    const groupName = screen.getByText(/Open Workspace Operations Review/i);
    const roleDescription = screen.getByText(/Coordinate longer-running operations reviews/i);

    expect(groupName).toHaveClass("[overflow-wrap:anywhere]");
    expect(roleDescription).toHaveClass("[overflow-wrap:anywhere]");
  });
});

describe("ScoutSkillsCell", () => {
  it("renders version and source badges for installed skills and breaks long group ids", () => {
    renderWithDashboardLanguage(<ScoutSkillsCell scout={scout} />);

    const skillBadge = screen.getByText("intent-classifier v1.0.0");
    const projectLocalBadge = screen.getByText("Project-local");
    const groupId = screen.getByText(/oc_very_long_group_identifier_for_wrapping_checks/i);

    expect(skillBadge).toHaveClass("[overflow-wrap:anywhere]");
    expect(projectLocalBadge).toBeInTheDocument();
    expect(groupId).toHaveClass("break-all");
  });
});

describe("ReviewQueueActionCell", () => {
  it("renders a visible review action for each queue row", () => {
    renderWithDashboardLanguage(
      <ReviewQueueActionCell
        active={false}
        onReview={() => {}}
      />,
    );

    expect(screen.getByRole("button", { name: "Review item" })).toBeInTheDocument();
  });
});

describe("partitionReviewCandidates", () => {
  it("keeps continuity notes out of the actionable review queue", () => {
    const result = partitionReviewCandidates([durableFactCandidate, installedSkillPatchCandidate, continuityNoteCandidate]);

    expect(result.actionable.map((item) => item.candidate_id)).toEqual(["candidate-001", "candidate-skill"]);
    expect(result.continuity.map((item) => item.candidate_id)).toEqual(["candidate-note"]);
  });
});

describe("MobileReviewQueueList", () => {
  it("renders a stacked mobile card with explicit review action", () => {
    renderWithDashboardLanguage(
      <MobileReviewQueueList
        items={[durableFactCandidate]}
        activeCandidateId={null}
        onReview={() => {}}
      />,
    );

    expect(screen.getByText(durableFactCandidate.summary)).toBeInTheDocument();
    expect(screen.getByText(durableFactCandidate.agent_id)).toHaveClass("break-all");
    expect(screen.getByRole("button", { name: "Review item" })).toBeInTheDocument();
  });
});

describe("ProjectAgentCard", () => {
  it("shows keeper skill badges with versions and sources on the project detail page", () => {
    renderWithDashboardLanguage(
      <ProjectAgentCard
        agent={keeper}
        installedSkillAssignments={keeperAssignments}
      />,
    );

    expect(screen.getByText("project-planner v1.3.0")).toBeInTheDocument();
    expect(screen.getByText("route-review v0.9.0")).toBeInTheDocument();
    expect(screen.getByText("Project-local")).toBeInTheDocument();
    expect(screen.getByText("Keeper")).toBeInTheDocument();
  });

  it("switches to a compact searchable skill browser when an agent has a large skill set", async () => {
    const user = userEvent.setup();

    renderWithDashboardLanguage(
      <ProjectAgentCard
        agent={keeper}
        installedSkillAssignments={manyKeeperAssignments}
      />,
    );

    expect(screen.getByText("120 skills")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Show all 120 skills" })).toBeInTheDocument();
    expect(screen.queryByText("skill-120 v1.0.120")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Show all 120 skills" }));

    expect(screen.getByRole("button", { name: "Collapse skills" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByPlaceholderText("Search skill name, version, or source")).toBeInTheDocument();
    expect(screen.getByText("Showing 120 of 120")).toBeInTheDocument();
    expect(screen.getByText("skill-120 v1.0.120")).toBeInTheDocument();

    await user.type(screen.getByPlaceholderText("Search skill name, version, or source"), "skill-120");

    expect(screen.getByText("Showing 1 of 120")).toBeInTheDocument();
    expect(screen.getByText("skill-120 v1.0.120")).toBeInTheDocument();
    expect(screen.queryByText("skill-119 v1.0.119")).not.toBeInTheDocument();
  });
});

describe("MobileScoutsList", () => {
  it("renders Scout cards without table-only layout on narrow screens", () => {
    renderWithDashboardLanguage(<MobileScoutsList scouts={[scout]} />);

    expect(screen.getByText(scout.group_name)).toBeInTheDocument();
    expect(screen.getByText(scout.group_id)).toHaveClass("break-all");
    expect(screen.getByText("intent-classifier v1.0.0")).toBeInTheDocument();
  });
});

describe("ReviewQueueDetailPanel", () => {
  it("shows post-run review detail, evidence, and operator actions for a durable fact candidate", () => {
    renderWithDashboardLanguage(
      <ReviewQueueDetailPanel
        item={durableFactCandidate}
        projectId="proj-001"
        actionResult={null}
        actionError={null}
        acting={false}
        onApprove={() => {}}
        onReject={() => {}}
      />,
    );

    expect(screen.getByRole("heading", { name: durableFactCandidate.summary })).toBeInTheDocument();
    expect(screen.getAllByText("MEMORY.md")).toHaveLength(2);
    expect(screen.getByText(/operator_preference/i)).toBeInTheDocument();
    expect(screen.getByText(/Please remember to send the weekly digest/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve & apply" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Reject" })).toBeEnabled();
    expect(screen.getByRole("link", { name: "Open sessions" })).toHaveAttribute(
      "href",
      "/projects/proj-001/sessions",
    );
    expect(screen.getByRole("link", { name: "Open audit" })).toHaveAttribute(
      "href",
      "/audit?scope=project&projectId=proj-001",
    );
  });

  it("keeps approve unavailable for continuity notes and exposes the dismiss action", () => {
    renderWithDashboardLanguage(
      <ReviewQueueDetailPanel
        item={continuityNoteCandidate}
        projectId="proj-001"
        actionResult={null}
        actionError={null}
        acting={false}
        onApprove={() => {}}
        onReject={() => {}}
      />,
    );

    expect(screen.getByRole("button", { name: "Approve" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Dismiss note" })).toBeEnabled();
    expect(screen.getAllByText(/runtime-managed/i).length).toBeGreaterThan(0);
  });

  it("describes installed local-copy patches as one-step governed apply actions", () => {
    renderWithDashboardLanguage(
      <ReviewQueueDetailPanel
        item={installedSkillPatchCandidate}
        projectId="proj-001"
        actionResult={null}
        actionError={null}
        acting={false}
        onApprove={() => {}}
        onReject={() => {}}
      />,
    );

    expect(screen.getByRole("button", { name: "Approve & apply" })).toBeEnabled();
    expect(screen.getByText(/applies the installed local-copy patch through the governed change flow now/i)).toBeInTheDocument();
  });
});

describe("ProjectDetailPage", () => {


  it("shows archived inspection copy and skips setup queries for archived projects", () => {
    const projectDetail: ProjectDetail = {
      agents: [],
      created_at: "2026-04-10T00:00:00Z",
      keeper_extension_assignments: [],
      keeper_installed_skills: [],
      keeper_skill_assignments: [],
      pm_user_id: "pm-001",
      project_id: "proj-001",
      project_name: "Archived project",
      recent_changes: [],
      scouts: [],
      status: "archived",
    };
    const seenQueryKeys: string[] = [];
    const disabledQueryKeys: string[] = [];

    reactQueryMocks.useQuery.mockImplementation(({ queryKey, enabled = true }: { queryKey: unknown[]; enabled?: boolean }) => {
      seenQueryKeys.push(String(queryKey[0]));
      if (queryKey[0] === "project") {
        return { data: projectDetail, isPending: false, error: null };
      }
      if (!enabled) {
        disabledQueryKeys.push(String(queryKey[0]));
        return { data: undefined, isPending: false, error: null };
      }
      if (queryKey[0] === "changes") {
        return { data: [] satisfies ChangeRecord[], isPending: false, error: null };
      }
      if (queryKey[0] === "post-run-review" && queryKey[2] === "candidates") {
        return { data: [durableFactCandidate], isPending: false, error: null };
      }
      if (queryKey[0] === "post-run-review" && queryKey[2] === "summary") {
        return { data: null, isPending: false, error: null };
      }
      throw new Error(`Unexpected query key: ${JSON.stringify(queryKey)}`);
    });

    renderWithDashboardLanguage(<ProjectDetailPage />);

    expect(screen.getByRole("heading", { name: "Archived project inspection only" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Archived workspace status" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Local Chat" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve & apply" })).not.toBeInTheDocument();
    expect(disabledQueryKeys).toContain("project-channels");
    expect(disabledQueryKeys).toContain("project-sessions");
    expect(disabledQueryKeys).toContain("project-local-chat-rooms");
  });

  it("keeps runtime continuity note selection independent from the actionable review queue", async () => {
    const user = userEvent.setup();
    const projectDetail: ProjectDetail = {
      agents: [keeper],
      created_at: "2026-04-10T00:00:00Z",
      keeper_extension_assignments: [],
      keeper_installed_skills: ["project-planner"],
      keeper_skill_assignments: keeperAssignments,
      pm_user_id: "pm-001",
      project_id: "proj-001",
      project_name: "Review queue project",
      recent_changes: [],
      scouts: [scout],
      status: "active",
    };
    const reviewSummary: PostRunReviewQueueSummary = {
      generated_at: "2026-04-15T10:00:00Z",
      total_pending: 3,
      total_stale: 0,
      total_expired: 0,
      type_stats: [
        {
          candidate_type: "durable_fact",
          pending_count: 1,
          stale_count: 0,
          expired_count: 0,
        },
        {
          candidate_type: "continuity_note",
          pending_count: 2,
          stale_count: 0,
          expired_count: 0,
        },
      ],
    };

    reactQueryMocks.useQuery.mockImplementation(({ queryKey }: { queryKey: unknown[] }) => {
      if (queryKey[0] === "project") {
        return { data: projectDetail, isPending: false, error: null };
      }
      if (queryKey[0] === "changes") {
        return { data: [] satisfies ChangeRecord[], isPending: false, error: null };
      }
      if (queryKey[0] === "post-run-review" && queryKey[2] === "candidates") {
        return {
          data: [durableFactCandidate, continuityNoteCandidate, secondContinuityNoteCandidate],
          isPending: false,
          error: null,
        };
      }
      if (queryKey[0] === "post-run-review" && queryKey[2] === "summary") {
        return { data: reviewSummary, isPending: false, error: null };
      }
      if (
        queryKey[0] === "project-channels"
        || queryKey[0] === "project-sessions"
        || queryKey[0] === "project-local-chat-rooms"
      ) {
        return { data: [], isPending: false, error: null };
      }
      throw new Error(`Unexpected query key: ${JSON.stringify(queryKey)}`);
    });

    renderWithDashboardLanguage(<ProjectDetailPage />);

    const continuityTable = screen.getByRole("table", { name: "Runtime continuity notes" });
    const continuityButtons = within(continuityTable).getAllByRole("button", { name: "Review item" });

    expect(screen.getByRole("heading", { name: continuityNoteCandidate.summary })).toBeInTheDocument();
    expect(continuityButtons[0]).toHaveClass("bg-[var(--text-primary)]");
    expect(continuityButtons[1]).toHaveClass("bg-[var(--surface-panel)]");

    await user.click(continuityButtons[1]);

    expect(screen.getByRole("heading", { name: secondContinuityNoteCandidate.summary })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: continuityNoteCandidate.summary })).not.toBeInTheDocument();
    expect(continuityButtons[0]).toHaveClass("bg-[var(--surface-panel)]");
    expect(continuityButtons[1]).toHaveClass("bg-[var(--text-primary)]");
  });

  it("collapses setup guidance once the project has runtime activity", async () => {
    const user = userEvent.setup();
    const projectDetail: ProjectDetail = {
      agents: [keeper],
      created_at: "2026-04-10T00:00:00Z",
      keeper_extension_assignments: [],
      keeper_installed_skills: ["project-planner"],
      keeper_skill_assignments: keeperAssignments,
      pm_user_id: "pm-001",
      project_id: "proj-001",
      project_name: "Active project",
      recent_changes: [],
      scouts: [],
      status: "active",
    };

    reactQueryMocks.useQuery.mockImplementation(({ queryKey }: { queryKey: unknown[] }) => {
      if (queryKey[0] === "project") {
        return { data: projectDetail, isPending: false, error: null };
      }
      if (queryKey[0] === "changes") {
        return { data: [] satisfies ChangeRecord[], isPending: false, error: null };
      }
      if (queryKey[0] === "post-run-review" && queryKey[2] === "candidates") {
        return { data: [], isPending: false, error: null };
      }
      if (queryKey[0] === "post-run-review" && queryKey[2] === "summary") {
        return { data: null, isPending: false, error: null };
      }
      if (queryKey[0] === "project-channels") {
        return { data: [], isPending: false, error: null };
      }
      if (queryKey[0] === "project-sessions") {
        return {
          data: [{ project_id: "proj-001", agent_role: "keeper", source: "web_direct" }],
          isPending: false,
          error: null,
        };
      }
      if (queryKey[0] === "project-local-chat-rooms") {
        return { data: [], isPending: false, error: null };
      }
      throw new Error(`Unexpected query key: ${JSON.stringify(queryKey)}`);
    });

    renderWithDashboardLanguage(<ProjectDetailPage />);

    expect(screen.getByText(/Runtime activity is present/i)).toBeInTheDocument();
    expect(screen.queryByText("1. Local validation")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Show setup details" }));

    expect(screen.getAllByText("1. Local validation").length).toBeGreaterThan(0);
  });
});
