"use client";

import { useEffect, useState } from "react";
import type {
  AuthorizedUser,
  ChannelInfo,
  ChangeRecord,
  CurrentUser,
  FeedbackRecord,
  InviteCodeInfo,
  MetricsData,
  ProjectDetail,
  ProjectSummary,
  TemplateInfo,
} from "@/types/api";

export type E2eMocks = {
  authenticated: boolean;
  mockUser: CurrentUser;
  mockProjects: ProjectSummary[];
  mockProjectDetail: ProjectDetail;
  mockMetrics: MetricsData;
  mockChanges: ChangeRecord[];
  mockFeedback: FeedbackRecord[];
  mockChannels: ChannelInfo[];
  mockAdminUsers: AuthorizedUser[];
  mockInviteCodes: InviteCodeInfo[];
  mockAuditEntries: unknown[];
  mockTemplates: TemplateInfo[];
};

const STATIC_E2E_MOCKS: E2eMocks = {
  authenticated: true,
  mockUser: {
    username: "admin",
    role: "admin",
    projects: ["proj-001", "proj-002"],
  },
  mockProjects: [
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
  ],
  mockProjectDetail: {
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
        role_description: "Monitor customer feedback in the group.",
        created_at: "2025-01-15T00:00:00Z",
      },
    ],
    recent_changes: [
      {
        change_id: "chg-001",
        project_id: "proj-001",
        change_type: "config_update",
        description: "Updated alert threshold",
        triggered_by: "keeper",
        status: "applied",
        diff_content: null,
        created_at: "2025-05-28T10:00:00Z",
        applied_at: "2025-05-28T10:05:00Z",
      },
    ],
  },
  mockMetrics: {
    metric_name: "negative_count",
    data_points: [
      { date: "2025-05-25", value: 12 },
      { date: "2025-05-26", value: 8 },
      { date: "2025-05-27", value: 15 },
      { date: "2025-05-28", value: 5 },
    ],
    total: 40,
  },
  mockChanges: [
    {
      change_id: "chg-001",
      project_id: "proj-001",
      change_type: "config_update",
      description: "Updated alert threshold",
      triggered_by: "keeper",
      status: "applied",
      diff_content: null,
      created_at: "2025-05-28T10:00:00Z",
      applied_at: "2025-05-28T10:05:00Z",
    },
  ],
  mockFeedback: [
    {
      feedback_id: "fb-001",
      project_id: "proj-001",
      group_id: "oc_grp1",
      raw_content: "App keeps crashing on startup",
      feedback_type: "bug_report",
      severity: "high",
      status: "pending",
      created_at: "2025-05-28T09:00:00Z",
      processed_at: null,
    },
  ],
  mockChannels: [],
  mockAdminUsers: [
    {
      username: "admin",
      name: "Admin User",
      role: "admin",
      status: "active",
      activation_expires_at: null,
      feishu_user_id: null,
      invited_by: null,
      created_at: "2025-01-01T00:00:00Z",
    },
    {
      username: "viewer",
      name: "Viewer User",
      role: "pm",
      status: "pending_activation",
      activation_expires_at: "2025-03-02T04:00:00Z",
      feishu_user_id: "ou_viewer1",
      invited_by: "admin",
      created_at: "2025-03-01T00:00:00Z",
    },
  ],
  mockInviteCodes: [
    {
      code: "INV-ABC123",
      created_by: "admin",
      used_by: null,
      used_at: null,
      expires_at: "2025-06-01T00:00:00Z",
      status: "active",
    },
  ],
  mockAuditEntries: [],
  mockTemplates: [
    {
      key: "sentiment-monitoring",
      name: "Sentiment Monitoring",
      description: "Monitor customer sentiment across groups",
    },
  ],
};

declare global {
  interface Window {
    __OPENHIVE_E2E_MOCKS__?: E2eMocks;
  }
}

const E2E_MOCKS_EVENT = "openhive:e2e-mocks-changed";

export function getE2eMocks(): E2eMocks | null {
  if (typeof window === "undefined") {
    return null;
  }
  if (window.__OPENHIVE_E2E_MOCKS__) {
    return window.__OPENHIVE_E2E_MOCKS__;
  }
  if (document.cookie.includes("session_token=mock-session-token")) {
    return STATIC_E2E_MOCKS;
  }
  return null;
}

export function setE2eAuthenticated(authenticated: boolean): void {
  const mocks = getE2eMocks();
  if (!mocks || typeof document === "undefined") {
    return;
  }
  mocks.authenticated = authenticated;
  if (authenticated) {
    document.cookie = "session_token=mock-session-token; path=/";
  } else {
    document.cookie = "session_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  }
  window.dispatchEvent(new Event(E2E_MOCKS_EVENT));
}

export function useE2eMocks(): E2eMocks | null {
  const [mocks, setMocks] = useState<E2eMocks | null>(null);

  useEffect(() => {
    const syncMocks = () => {
      setMocks(getE2eMocks());
    };

    syncMocks();
    window.addEventListener(E2E_MOCKS_EVENT, syncMocks);

    return () => {
      window.removeEventListener(E2E_MOCKS_EVENT, syncMocks);
    };
  }, []);

  return mocks;
}
