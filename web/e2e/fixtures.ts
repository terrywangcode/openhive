/**
 * Shared mock data for E2E tests.
 * Field names must match the TypeScript interfaces in src/types/api.ts.
 */

export const mockUser = {
  uid: "user-001",
  username: "admin",
  role: "admin",
  feishu_user_id: "",
};

export const mockProjects = [
  {
    project_id: "proj-001",
    project_name: "Xiaomi Auto",
    status: "active",
    pm_user_id: "admin",
    keeper_status: "active",
    scout_count: 3,
    forager_status: "running",
    today_negative_count: 5,
    pending_feedback_count: 2,
    created_at: "2025-01-01T00:00:00Z",
  },
  {
    project_id: "proj-002",
    project_name: "Test Project",
    status: "active",
    pm_user_id: "admin",
    keeper_status: "idle",
    scout_count: 1,
    forager_status: null,
    today_negative_count: 0,
    pending_feedback_count: 0,
    created_at: "2025-02-01T00:00:00Z",
  },
];

export const mockProjectDetail = {
  project_id: "proj-001",
  project_name: "Xiaomi Auto",
  status: "active",
  pm_user_id: "admin",
  created_at: "2025-01-01T00:00:00Z",
  agents: [
    {
      agent_id: "keeper:proj-001",
      agent_type: "keeper",
      status: "active",
      last_active: "2025-06-01T12:00:00Z",
      error_message: null,
    },
  ],
  scouts: [
    {
      agent_id: "scout:proj-001:grp1",
      group_id: "oc_grp1",
      group_name: "Customer Group A",
      group_type: "client",
      status: "active",
      installed_skills: ["intent-classifier"],
      channel_id: "ch-001",
      created_at: "2025-01-15T00:00:00Z",
    },
  ],
  recent_changes: [
    {
      id: 1,
      change_type: "config_update",
      description: "Updated alert threshold",
      status: "applied",
      created_at: "2025-05-28T10:00:00Z",
      agent_id: "keeper:proj-001",
    },
  ],
};

export const mockMetrics = {
  metric_name: "negative_count",
  data_points: [
    { date: "2025-05-25", value: 12 },
    { date: "2025-05-26", value: 8 },
    { date: "2025-05-27", value: 15 },
    { date: "2025-05-28", value: 5 },
  ],
};

export const mockChanges = [
  {
    id: 1,
    change_type: "config_update",
    description: "Updated alert threshold",
    status: "applied",
    created_at: "2025-05-28T10:00:00Z",
    agent_id: "keeper:proj-001",
  },
];

export const mockAdminUsers = [
  {
    username: "admin",
    role: "admin",
    feishu_user_id: "",
    created_at: "2025-01-01T00:00:00Z",
  },
  {
    username: "viewer",
    role: "viewer",
    feishu_user_id: "ou_viewer1",
    created_at: "2025-03-01T00:00:00Z",
  },
];

export const mockInviteCodes = [
  {
    code: "INV-ABC123",
    created_by: "admin",
    used_by: null,
    created_at: "2025-05-01T00:00:00Z",
    expires_at: "2025-06-01T00:00:00Z",
  },
];

export const mockAuditEntries = [
  {
    id: 1,
    action: "project.created",
    actor: "admin",
    detail: "Created project Xiaomi Auto",
    created_at: "2025-01-01T00:00:00Z",
  },
  {
    id: 2,
    action: "scout.created",
    actor: "keeper:proj-001",
    detail: "Created Scout for Customer Group A",
    created_at: "2025-01-15T00:00:00Z",
  },
];

export const mockFeedback = [
  {
    id: 1,
    raw_content: "App keeps crashing on startup",
    processed: false,
    created_at: "2025-05-28T09:00:00Z",
    group_id: "oc_grp1",
  },
];

export const mockTemplates = [
  {
    id: "sentiment-monitoring",
    name: "Sentiment Monitoring",
    description: "Monitor customer sentiment across groups",
  },
];
