"use client";

import { useEffect, useState } from "react";
import type {
  AIModelCatalogEntry,
  AIProviderEntry,
  AgentRunDetail,
  AgentRunListItem,
  AuthorizedUser,
  ChannelInfo,
  ChangeRecord,
  ConversationSessionDetail,
  CurrentUser,
  EffectiveAgentAISettings,
  ExtensionCatalogRecord,
  PlatformExtensionEntitlementRecord,
  PlatformExtensionGovernanceRecord,
  SignalRecord,
  InstalledExtensionRecord,
  InviteCodeInfo,
  LocalChatRoomDetail,
  MarketplaceSourceRecord,
  MetricsData,
  OrphanedProjectInfo,
  PlatformAISettings,
  PlatformSkillUserPolicyInfo,
  ProjectDetail,
  ProjectAISettingsResponse,
  ProjectOperationalActionSettingsInfo,
  ProjectSkillPolicyInfo,
  PromptReviewConfig,
  PromptTestRecord,
  ProjectSummary,
  QueenMonitorStatus,
  TemplateInfo,
  TokenUsageDayRow,
  TokenUsageScopeRow,
  DevTaskRuntimeEventPage,
  packages__shared__api_types__DevTaskArtifactContent as DevTaskArtifactContent,
  packages__shared__api_types__DevTaskArtifactInfo as DevTaskArtifactInfo,
  packages__shared__api_types__DevTaskInfo as DevTaskInfo,
} from "@/types/api";

export type E2eMocks = {
  authenticated: boolean;
  mockUser: CurrentUser;
  mockProjects: ProjectSummary[];
  mockProjectDetail: ProjectDetail;
  mockInstalledSkillContents: Record<string, { skill_markdown: string; script_content: string }>;
  mockMetrics: MetricsData;
  mockChanges: ChangeRecord[];
  mockSignals: SignalRecord[];
  mockChannels: ChannelInfo[];
  mockProjectSessions: ConversationSessionDetail[];
  mockLocalChatRooms: LocalChatRoomDetail[];
  mockProjectRuns: AgentRunListItem[];
  mockPromptReviewConfig: PromptReviewConfig;
  mockPromptTests: PromptTestRecord[];
  mockDevTasks: DevTaskInfo[];
  mockDevTaskArtifacts: Record<string, DevTaskArtifactInfo[]>;
  mockDevTaskArtifactContents: Record<string, DevTaskArtifactContent>;
  mockDevTaskRuntimeEvents: Record<string, DevTaskRuntimeEventPage>;
  mockTokenUsage: TokenUsageDayRow[];
  mockAgentTokenUsage: TokenUsageScopeRow[];
  mockSessionTokenUsage: TokenUsageScopeRow[];
  mockAdminUsers: AuthorizedUser[];
  mockInviteCodes: InviteCodeInfo[];
  mockOrphanedProjects: OrphanedProjectInfo[];
  mockAiModels: AIModelCatalogEntry[];
  mockAiProviders: AIProviderEntry[];
  mockPlatformAiSettings: PlatformAISettings;
  mockPlatformSkillUserPolicy: PlatformSkillUserPolicyInfo;
  mockProjectAiSettings: ProjectAISettingsResponse;
  mockProjectOperationalActionSettings: ProjectOperationalActionSettingsInfo;
  mockProjectSkillPolicy: ProjectSkillPolicyInfo;
  mockEffectiveAgentAiSettings: EffectiveAgentAISettings[];
  mockPlatformExtensionEntitlements: PlatformExtensionEntitlementRecord[];
  mockPlatformExtensionGovernance: PlatformExtensionGovernanceRecord[];
  mockExtensionCatalog: ExtensionCatalogRecord[];
  mockInstalledExtensions: InstalledExtensionRecord[];
  mockMarketplaceSources: MarketplaceSourceRecord[];
  mockQueenStatus: QueenMonitorStatus;
  mockQueenRuns: AgentRunListItem[];
  mockQueenRunDetail: AgentRunDetail;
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
      project_name: "Project Atlas",
      status: "active",
      pm_user_id: "admin",
      keeper_status: "active",
      scout_count: 3,
      pipeline_status: "running",
      today_signal_count: 5,
      pending_signal_count: 2,
      created_at: "2025-01-01T00:00:00Z",
    },
    {
      project_id: "proj-002",
      project_name: "Test Project",
      status: "active",
      pm_user_id: "admin",
      keeper_status: "idle",
      scout_count: 1,
      pipeline_status: null,
      today_signal_count: 0,
      pending_signal_count: 0,
      created_at: "2025-02-01T00:00:00Z",
    },
  ],
  mockProjectDetail: {
    project_id: "proj-001",
    project_name: "Project Atlas",
    status: "active",
    pm_user_id: "admin",
    created_at: "2025-01-01T00:00:00Z",
    keeper_installed_skills: ["project-planner"],
    keeper_skill_assignments: [
      { name: "project-planner", version: "2.0.0", source: "project-local" },
    ],
    keeper_extension_assignments: [],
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
        installed_skill_assignments: [
          { name: "intent-classifier", version: "1.0.0", source: "builtin" },
        ],
        extension_assignments: [],
        channel_id: "ch-001",
        role_description: "Track project signals in the group.",
        created_at: "2025-01-15T00:00:00Z",
      },
    ],
    recent_changes: [
      {
        change_id: "chg-001",
        project_id: "proj-001",
        agent_id: "keeper:proj-001",
        change_type: "config_update",
        description: "Updated alert threshold",
        triggered_by: "keeper",
        status: "applied",
        diff_content: null,
        related_run_id: null,
        related_trace_id: null,
        created_at: "2025-05-28T10:00:00Z",
        applied_at: "2025-05-28T10:05:00Z",
      },
      {
        change_id: "chg-queen-project-001",
        project_id: "proj-001",
        agent_id: "queen:__platform__",
        change_type: "manual",
        description: "Queen restarted this project's Keeper after silent-agent detection.",
        triggered_by: "system",
        status: "applied",
        diff_content: "event=restart_keeper\nrun_id=queen-run-001\ntrace_id=trace-queen-001\nproject_id=proj-001",
        related_run_id: "queen-run-001",
        related_trace_id: "trace-queen-001",
        created_at: "2025-06-01T09:07:05Z",
        applied_at: null,
      },
    ],
  },
  mockInstalledSkillContents: {
    "keeper:proj-001::project-planner": {
      skill_markdown: `---
name: project-planner
version: 2.0.0
description: Project planner
skill_type: handler
compatible_agent_roles:
  - keeper
---
`,
      script_content: `import json, sys
json.load(sys.stdin)
json.dump({"result": {"reply": "project planner ready"}, "error": None}, sys.stdout)
`,
    },
    "scout:proj-001:grp1::intent-classifier": {
      skill_markdown: `---
name: intent-classifier
version: 1.0.0
description: Intent classifier
skill_type: handler
compatible_agent_roles:
  - scout
---
`,
      script_content: `import json, sys
json.load(sys.stdin)
json.dump({"result": {"reply": "intent classifier ready"}, "error": None}, sys.stdout)
`,
    },
  },
  mockMetrics: {
    metric_name: "signal_count",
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
      agent_id: "keeper:proj-001",
      change_type: "config_update",
      description: "Updated alert threshold",
      triggered_by: "keeper",
      status: "applied",
      diff_content: null,
      related_run_id: null,
      related_trace_id: null,
      created_at: "2025-05-28T10:00:00Z",
      applied_at: "2025-05-28T10:05:00Z",
    },
    {
      change_id: "chg-queen-project-001",
      project_id: "proj-001",
      agent_id: "queen:__platform__",
      change_type: "manual",
      description: "Queen restarted this project's Keeper after silent-agent detection.",
      triggered_by: "system",
      status: "applied",
      diff_content: "event=restart_keeper\nrun_id=queen-run-001\ntrace_id=trace-queen-001\nproject_id=proj-001",
      related_run_id: "queen-run-001",
      related_trace_id: "trace-queen-001",
      created_at: "2025-06-01T09:07:05Z",
      applied_at: null,
    },
    {
      change_id: "chg-queen-001",
      project_id: null,
      agent_id: "queen:__platform__",
      change_type: "manual",
      description: "Queen restarted Keeper for project 'proj-001' after silent-agent detection.",
      triggered_by: "system",
      status: "applied",
      diff_content: "event=restart_keeper\nrun_id=queen-run-001\ntrace_id=trace-queen-001\nproject_id=proj-001",
      related_run_id: "queen-run-001",
      related_trace_id: "trace-queen-001",
      created_at: "2025-06-01T09:07:05Z",
      applied_at: null,
    },
  ],
  mockSignals: [
    {
      signal_id: "fb-001",
      project_id: "proj-001",
      group_id: "oc_grp1",
      raw_content: "App keeps crashing on startup",
      signal_type: "bug_report",
      severity: "high",
      status: "pending",
      created_at: "2025-05-28T09:00:00Z",
      processed_at: null,
    },
  ],
  mockChannels: [],
  mockProjectSessions: [
    {
      session_id: "sess-web-direct-001",
      project_id: "proj-001",
      agent_id: "keeper:proj-001",
      agent_role: "keeper",
      source: "web_direct",
      counterparty_id: "admin",
      counterparty_name: "Admin User",
      group_id: null,
      status: "active",
      message_count: 2,
      started_at: "2025-06-01T10:40:00Z",
      last_message_at: "2025-06-01T10:40:08Z",
      last_trace_id: "trace-keeper-local-001",
      messages: [
        {
          message_id: "msg-web-direct-001",
          session_id: "sess-web-direct-001",
          project_id: "proj-001",
          agent_id: "keeper:proj-001",
          run_id: "run-keeper-local-001",
          trace_id: "trace-keeper-local-001",
          role: "user",
          sender_id: "admin",
          sender_name: "Admin User",
          content_text: "Give me the fastest way to try OpenHive without Feishu.",
          content_json: {},
          message_source_id: null,
          created_at: "2025-06-01T10:40:00Z",
        },
        {
          message_id: "msg-web-direct-002",
          session_id: "sess-web-direct-001",
          project_id: "proj-001",
          agent_id: "keeper:proj-001",
          run_id: "run-keeper-local-001",
          trace_id: "trace-keeper-local-001",
          role: "assistant",
          sender_id: null,
          sender_name: "Keeper",
          content_text:
            "Open Local Chat, send me a dashboard message, then create a Scout room for a zero-dependency loop.",
          content_json: {},
          message_source_id: null,
          created_at: "2025-06-01T10:40:08Z",
        },
      ],
    },
    {
      session_id: "sess-web-group-001",
      project_id: "proj-001",
      agent_id: "scout:proj-001:launch-ops",
      agent_role: "scout",
      source: "web_group",
      counterparty_id: null,
      counterparty_name: "Launch Ops",
      group_id: "room-launch-ops",
      status: "active",
      message_count: 4,
      started_at: "2025-06-01T10:50:00Z",
      last_message_at: "2025-06-01T10:51:05Z",
      last_trace_id: "trace-scout-local-002",
      messages: [
        {
          message_id: "msg-web-group-001",
          session_id: "sess-web-group-001",
          project_id: "proj-001",
          agent_id: "scout:proj-001:launch-ops",
          run_id: "run-scout-local-001",
          trace_id: "trace-scout-local-001",
          role: "user",
          sender_id: "local:alice",
          sender_name: "Alice",
          content_text: "Beta users say onboarding is clear but the invite step feels slow.",
          content_json: {},
          message_source_id: null,
          created_at: "2025-06-01T10:50:00Z",
        },
        {
          message_id: "msg-web-group-002",
          session_id: "sess-web-group-001",
          project_id: "proj-001",
          agent_id: "scout:proj-001:launch-ops",
          run_id: "run-scout-local-001",
          trace_id: "trace-scout-local-001",
          role: "assistant",
          sender_id: null,
          sender_name: "Scout",
          content_text:
            "I can track that as a launch-friction signal cluster and group follow-up questions by invite-step delay.",
          content_json: {},
          message_source_id: null,
          created_at: "2025-06-01T10:50:09Z",
        },
        {
          message_id: "msg-web-group-003",
          session_id: "sess-web-group-001",
          project_id: "proj-001",
          agent_id: "scout:proj-001:launch-ops",
          run_id: "run-scout-local-002",
          trace_id: "trace-scout-local-002",
          role: "user",
          sender_id: "local:bob",
          sender_name: "Bob",
          content_text: "Please also watch for comments about Local Chat being enough for evaluation.",
          content_json: {},
          message_source_id: null,
          created_at: "2025-06-01T10:51:00Z",
        },
        {
          message_id: "msg-web-group-004",
          session_id: "sess-web-group-001",
          project_id: "proj-001",
          agent_id: "scout:proj-001:launch-ops",
          run_id: "run-scout-local-002",
          trace_id: "trace-scout-local-002",
          role: "assistant",
          sender_id: null,
          sender_name: "Scout",
          content_text:
            "Got it. I will separate zero-dependency praise from requests for real external channels.",
          content_json: {},
          message_source_id: null,
          created_at: "2025-06-01T10:51:05Z",
        },
      ],
    },
  ],
  mockLocalChatRooms: [
    {
      room_id: "room-launch-ops",
      project_id: "proj-001",
      room_name: "Launch Ops",
      scout_agent_id: "scout:proj-001:launch-ops",
      source: "web_group",
      transcript_session_id: "sess-web-group-001",
      message_count: 4,
      last_trace_id: "trace-scout-local-002",
      last_message_at: "2025-06-01T10:51:05Z",
      created_at: "2025-06-01T10:49:30Z",
      messages: [
        {
          message_id: "msg-web-group-001",
          session_id: "sess-web-group-001",
          project_id: "proj-001",
          agent_id: "scout:proj-001:launch-ops",
          run_id: "run-scout-local-001",
          trace_id: "trace-scout-local-001",
          role: "user",
          sender_id: "local:alice",
          sender_name: "Alice",
          content_text: "Beta users say onboarding is clear but the invite step feels slow.",
          content_json: {},
          message_source_id: null,
          created_at: "2025-06-01T10:50:00Z",
        },
        {
          message_id: "msg-web-group-002",
          session_id: "sess-web-group-001",
          project_id: "proj-001",
          agent_id: "scout:proj-001:launch-ops",
          run_id: "run-scout-local-001",
          trace_id: "trace-scout-local-001",
          role: "assistant",
          sender_id: null,
          sender_name: "Scout",
          content_text:
            "I can track that as a launch-friction signal cluster and group follow-up questions by invite-step delay.",
          content_json: {},
          message_source_id: null,
          created_at: "2025-06-01T10:50:09Z",
        },
        {
          message_id: "msg-web-group-003",
          session_id: "sess-web-group-001",
          project_id: "proj-001",
          agent_id: "scout:proj-001:launch-ops",
          run_id: "run-scout-local-002",
          trace_id: "trace-scout-local-002",
          role: "user",
          sender_id: "local:bob",
          sender_name: "Bob",
          content_text: "Please also watch for comments about Local Chat being enough for evaluation.",
          content_json: {},
          message_source_id: null,
          created_at: "2025-06-01T10:51:00Z",
        },
        {
          message_id: "msg-web-group-004",
          session_id: "sess-web-group-001",
          project_id: "proj-001",
          agent_id: "scout:proj-001:launch-ops",
          run_id: "run-scout-local-002",
          trace_id: "trace-scout-local-002",
          role: "assistant",
          sender_id: null,
          sender_name: "Scout",
          content_text:
            "Got it. I will separate zero-dependency praise from requests for real external channels.",
          content_json: {},
          message_source_id: null,
          created_at: "2025-06-01T10:51:05Z",
        },
      ],
    },
  ],
  mockProjectRuns: [
    {
      run_id: "run-keeper-local-001",
      trace_id: "trace-keeper-local-001",
      project_id: "proj-001",
      agent_id: "keeper:proj-001",
      role: "keeper",
      invocation_source: "web_direct",
      sender_name: "Admin User",
      status: "completed",
      llm_calls: 2,
      tool_calls: 1,
      total_input_tokens: 1240,
      total_output_tokens: 620,
      duration_ms: 4200,
      started_at: "2025-06-01T10:40:00Z",
      finished_at: "2025-06-01T10:40:08Z",
    },
    {
      run_id: "run-scout-local-002",
      trace_id: "trace-scout-local-002",
      project_id: "proj-001",
      agent_id: "scout:proj-001:launch-ops",
      role: "scout",
      invocation_source: "web_group",
      sender_name: "Bob",
      status: "running",
      llm_calls: 1,
      tool_calls: 2,
      total_input_tokens: 860,
      total_output_tokens: 410,
      duration_ms: null,
      started_at: "2025-06-01T10:51:00Z",
      finished_at: null,
    },
  ],
  mockPromptReviewConfig: {
    project_id: "proj-001",
    pipeline_id: "pipeline:proj-001",
    pipeline_name: "daily-signal-review",
    steps: [
      {
        step_id: "classify",
        prompt: "Summarize the latest project activity with severity and owner.",
        production_prompt: "Summarize the latest project activity with severity and owner.",
        shadow_prompt: "Summarize the latest project activity, include severity, owner, and next recommended action.",
      },
    ],
  },
  mockPromptTests: [
    {
      test_id: "prompt-test-001",
      project_id: "proj-001",
      pipeline_id: "pipeline:proj-001",
      run_at: "2025-06-01T09:30:00Z",
      production_prompt: "Summarize the latest project activity with severity and owner.",
      shadow_prompt: "Summarize the latest project activity, include severity, owner, and next recommended action.",
      input_sample: [
        { group: "Launch Ops", text: "Invite step still feels slow for new evaluators." },
        { group: "Customer Group A", text: "Local Chat is enough for early evaluation." },
      ],
      production_output: [
        "Severity: medium. Owner: PM. Invite step feels slow.",
        "Severity: low. Owner: PM. Local Chat helps evaluation.",
      ],
      shadow_output: [
        "Severity: medium. Owner: PM. Invite step feels slow. Next action: review invite onboarding copy.",
        "Severity: low. Owner: PM. Local Chat helps evaluation. Next action: keep zero-dependency onboarding visible.",
      ],
      diff_count: 2,
      total_count: 2,
      status: "pending",
      created_at: "2025-06-01T09:31:00Z",
    },
    {
      test_id: "prompt-test-002",
      project_id: "proj-001",
      pipeline_id: "pipeline:proj-001",
      run_at: "2025-05-31T16:10:00Z",
      production_prompt: "Classify new project signals by severity.",
      shadow_prompt: "Classify new project signals by severity and suggest an owner.",
      input_sample: [{ group: "Customer Group A", text: "App keeps crashing on startup." }],
      production_output: ["Severity: high."],
      shadow_output: ["Severity: high. Owner: Engineering."],
      diff_count: 1,
      total_count: 1,
      status: "approved",
      created_at: "2025-05-31T16:11:00Z",
    },
  ],
  mockDevTasks: [
    {
      id: "task-002",
      project_id: "proj-001",
      requested_by: "admin",
      requested_via_agent_id: "keeper:proj-001",
      backend: "codex",
      task_type: "modify_project_asset",
      status: "awaiting_approval",
      network_mode: "disabled",
      recipe_id: null,
      execution_profile_id: null,
      workspace_path: "/sandbox/tasks/task-002/repo",
      target_paths: ["web/src/app/projects/[id]/dev-tasks/page.tsx"],
      prompt: "Add a minimal dev-task review and approval surface for the dashboard.",
      acceptance_criteria: [
        "PMs can inspect task status and changed files",
        "PMs can approve or reject from the project workspace",
      ],
      result_summary: "Review surface is ready for PM approval.",
      patch_manifest: {
        patch_path: "/sandbox/tasks/task-002/artifacts/changes.patch",
        changed_files: [
          "web/src/app/projects/[id]/dev-tasks/page.tsx",
          "web/src/components/project-workspace-tabs.tsx",
        ],
        artifact_count: 3,
      },
      test_summary: {
        summary: "Component and page tests pass.",
      },
      created_at: "2025-06-01T11:15:00Z",
      started_at: "2025-06-01T11:15:12Z",
      finished_at: "2025-06-01T11:17:44Z",
      latest_event: {
        id: 12,
        event_type: "awaiting_approval",
        payload: {
          status: "awaiting_approval",
          summary: "Patch generated and waiting for PM review.",
          changed_file_count: 2,
          artifact_count: 3,
        },
        created_at: "2025-06-01T11:17:44Z",
      },
      runtime: {
        backend_run_id: "sandbox-run-002",
        status: "completed",
        execution_class: "sandbox_local",
        workspace_path: "/sandbox/tasks/task-002/repo",
        artifact_root: "/sandbox/tasks/task-002/artifacts",
        log_root: "/sandbox/tasks/task-002/logs",
        started_at: "2025-06-01T11:15:12Z",
        finished_at: "2025-06-01T11:17:44Z",
      },
    },
    {
      id: "task-001",
      project_id: "proj-001",
      requested_by: "admin",
      requested_via_agent_id: "keeper:proj-001",
      backend: "codex",
      task_type: "analysis",
      status: "running",
      network_mode: "disabled",
      recipe_id: "recipe.tabular_analysis",
      execution_profile_id: "profile.tabular_transform",
      workspace_path: "/sandbox/tasks/task-001/repo",
      target_paths: ["docs/runtime/sandbox.md"],
      prompt: "Audit the current sandbox surface and summarize the missing product pieces.",
      acceptance_criteria: [
        "Document the current backend coverage",
        "Identify the missing dashboard approval path",
      ],
      result_summary: "Collecting current runtime evidence.",
      patch_manifest: null,
      test_summary: null,
      created_at: "2025-06-01T10:55:00Z",
      started_at: "2025-06-01T10:55:10Z",
      finished_at: null,
      latest_event: {
        id: 8,
        event_type: "running",
        payload: {
          status: "running",
          summary: "Sandbox task is still collecting context.",
        },
        created_at: "2025-06-01T10:56:00Z",
      },
      runtime: {
        backend_run_id: "sandbox-run-001",
        status: "running",
        execution_class: "sandbox_local",
        workspace_path: "/sandbox/tasks/task-001/repo",
        artifact_root: "/sandbox/tasks/task-001/artifacts",
        log_root: "/sandbox/tasks/task-001/logs",
        started_at: "2025-06-01T10:55:10Z",
        finished_at: null,
      },
    },
  ],
  mockDevTaskArtifacts: {
    "task-002": [
      {
        artifact_id: "summary",
        kind: "summary",
        path: "/sandbox/tasks/task-002/artifacts/summary.md",
        size_bytes: 184,
        summary: "Task summary",
        metadata: {},
      },
      {
        artifact_id: "patch",
        kind: "patch",
        path: "/sandbox/tasks/task-002/artifacts/changes.patch",
        size_bytes: 312,
        summary: "Patch preview",
        metadata: {},
      },
      {
        artifact_id: "test-summary",
        kind: "test_summary",
        path: "/sandbox/tasks/task-002/artifacts/test-summary.txt",
        size_bytes: 54,
        summary: "Tests",
        metadata: {},
      },
    ],
    "task-001": [],
  },
  mockDevTaskArtifactContents: {
    summary: {
      artifact_id: "summary",
      kind: "summary",
      encoding: "utf-8",
      content: "Implemented a project-scoped review surface and wired approval controls into the dashboard.",
      size_bytes: 184,
      metadata: {},
    },
    patch: {
      artifact_id: "patch",
      kind: "patch",
      encoding: "utf-8",
      content: "diff --git a/web/src/components/project-workspace-tabs.tsx b/web/src/components/project-workspace-tabs.tsx\n+ add Dev Tasks tab\n",
      size_bytes: 312,
      metadata: {},
    },
    "test-summary": {
      artifact_id: "test-summary",
      kind: "test_summary",
      encoding: "utf-8",
      content: "vitest: 2 passed\npytest: gateway facade passed\n",
      size_bytes: 54,
      metadata: {},
    },
  },
  mockDevTaskRuntimeEvents: {
    "task-002": {
      items: [
        {
          sequence_no: 1,
          event_kind: "lifecycle",
          created_at: "2025-06-01T11:15:12Z",
          payload: {
            status: "running",
            backend: "codex",
            summary: "Task started.",
            terminal: false,
          },
        },
        {
          sequence_no: 2,
          event_kind: "artifact_ready",
          created_at: "2025-06-01T11:17:10Z",
          payload: {
            artifact_id: "patch",
            kind: "patch",
            path: "/sandbox/tasks/task-002/artifacts/changes.patch",
            size_bytes: 312,
            summary: "Patch preview ready.",
          },
        },
      ],
      next_after: 2,
    },
    "task-001": {
      items: [
        {
          sequence_no: 1,
          event_kind: "stdout",
          created_at: "2025-06-01T10:55:30Z",
          payload: {
            line: "Inspecting current sandbox coverage...",
            line_no: 1,
          },
        },
      ],
      next_after: 1,
    },
  },
  mockTokenUsage: [
    { date: "2025-06-01", model: "gpt-5.4", input_tokens: 1200, output_tokens: 620 },
    { date: "2025-05-31", model: "gpt-5.4", input_tokens: 980, output_tokens: 540 },
    { date: "2025-05-31", model: "gpt-5.4-mini", input_tokens: 410, output_tokens: 220 },
  ],
  mockAgentTokenUsage: [
    {
      scope_id: "keeper:proj-001",
      model: "gpt-5.4",
      input_tokens: 2180,
      output_tokens: 1160,
      cache_read_tokens: 0,
      cache_write_tokens: 0,
      request_count: 12,
      error_count: 0,
      estimated_cost_usd: 1.82,
    },
    {
      scope_id: "scout:proj-001:launch-ops",
      model: "gpt-5.4-mini",
      input_tokens: 410,
      output_tokens: 220,
      cache_read_tokens: 0,
      cache_write_tokens: 0,
      request_count: 4,
      error_count: 0,
      estimated_cost_usd: 0.24,
    },
  ],
  mockSessionTokenUsage: [
    {
      scope_id: "sess-web-direct-001",
      model: "gpt-5.4",
      input_tokens: 1240,
      output_tokens: 620,
      cache_read_tokens: 0,
      cache_write_tokens: 0,
      request_count: 6,
      error_count: 0,
      estimated_cost_usd: 0.96,
    },
    {
      scope_id: "sess-web-group-001",
      model: "gpt-5.4-mini",
      input_tokens: 410,
      output_tokens: 220,
      cache_read_tokens: 0,
      cache_write_tokens: 0,
      request_count: 4,
      error_count: 0,
      estimated_cost_usd: 0.24,
    },
  ],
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
  mockOrphanedProjects: [
    {
      project_id: "bg08_local_proof_1776476801",
      project_name: "BG08 Local Proof 1776476801",
      pm_user_id: "admin",
      config_path: "projects/bg08_local_proof_1776476801/config.yaml",
      created_at: "2026-04-18T08:10:00Z",
    },
    {
      project_id: "skill_smoke_fdc23e7e",
      project_name: "Skill Smoke Fdc23e7e",
      pm_user_id: "admin",
      config_path: "projects/skill_smoke_fdc23e7e/config.yaml",
      created_at: "2026-04-18T09:45:00Z",
    },
  ],
  mockAiModels: [
    {
      model_id: "claude-sonnet-4-6",
      provider: "anthropic",
      context_window: 200000,
      max_output: 16384,
      display_name: "Claude Sonnet 4.6",
      base_url: null,
      enabled: true,
      provider_enabled: true,
    },
    {
      model_id: "qwen-plus",
      provider: "qwen",
      context_window: 131072,
      max_output: 8192,
      display_name: "Qwen Plus",
      base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
      enabled: true,
      provider_enabled: true,
    },
    {
      model_id: "qwen3-max",
      provider: "qwen",
      context_window: 131072,
      max_output: 8192,
      display_name: "Qwen3 Max",
      base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
      enabled: true,
      provider_enabled: true,
    },
    {
      model_id: "deepseek-chat",
      provider: "deepseek",
      context_window: 64000,
      max_output: 8192,
      display_name: "DeepSeek Chat",
      base_url: "https://api.deepseek.com/v1",
      enabled: true,
      provider_enabled: false,
    },
    {
      model_id: "ollama/qwen2.5:14b",
      provider: "ollama",
      context_window: 32768,
      max_output: 4096,
      display_name: "Ollama Qwen2.5 14B",
      base_url: "http://localhost:11434/v1",
      enabled: true,
      provider_enabled: true,
    },
  ],
  mockAiProviders: [
    {
      provider_id: "anthropic",
      adapter_type: "anthropic",
      enabled: true,
      display_name: "Anthropic",
      base_url_override: null,
      secret_binding_mode: "env",
      secret_binding_status: "bound",
      secret_masked_value: null,
      secret_last_checked_at: "2025-06-01T08:45:00Z",
      secret_last_rotated_at: null,
      secret_last_rotated_by: null,
      updated_at: "2025-06-01T08:30:00Z",
      updated_by: "admin",
      models: [
        {
          model_id: "claude-sonnet-4-6",
          enabled: true,
          display_name: "Claude Sonnet 4.6",
          context_window: 200000,
          max_output: 16384,
          base_url: null,
          input_price_usd_per_million: 3,
          output_price_usd_per_million: 15,
          cache_read_price_usd_per_million: null,
          cache_write_price_usd_per_million: null,
          pricing_source: "default",
          pricing_updated_at: "2025-06-01T08:30:00Z",
          pricing_updated_by: "system",
          updated_at: "2025-06-01T08:30:00Z",
          updated_by: "admin",
        },
      ],
    },
    {
      provider_id: "qwen",
      adapter_type: "openai_compatible",
      enabled: true,
      display_name: "Qwen",
      base_url_override: "https://dashscope.aliyuncs.com/compatible-mode/v1",
      secret_binding_mode: "env",
      secret_binding_status: "bound",
      secret_masked_value: null,
      secret_last_checked_at: "2025-06-01T08:44:00Z",
      secret_last_rotated_at: null,
      secret_last_rotated_by: null,
      updated_at: "2025-06-01T08:31:00Z",
      updated_by: "admin",
      models: [
        {
          model_id: "qwen-plus",
          enabled: true,
          display_name: "Qwen Plus",
          context_window: 131072,
          max_output: 8192,
          base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
          input_price_usd_per_million: null,
          output_price_usd_per_million: null,
          cache_read_price_usd_per_million: null,
          cache_write_price_usd_per_million: null,
          pricing_source: "unconfigured",
          pricing_updated_at: null,
          pricing_updated_by: null,
          updated_at: "2025-06-01T08:31:00Z",
          updated_by: "admin",
        },
        {
          model_id: "qwen3-max",
          enabled: true,
          display_name: "Qwen3 Max",
          context_window: 131072,
          max_output: 8192,
          base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
          input_price_usd_per_million: 1.6,
          output_price_usd_per_million: 6.4,
          cache_read_price_usd_per_million: null,
          cache_write_price_usd_per_million: null,
          pricing_source: "default",
          pricing_updated_at: "2025-06-01T08:31:00Z",
          pricing_updated_by: "system",
          updated_at: "2025-06-01T08:31:00Z",
          updated_by: "admin",
        },
      ],
    },
    {
      provider_id: "deepseek",
      adapter_type: "openai_compatible",
      enabled: false,
      display_name: "DeepSeek",
      base_url_override: null,
      secret_binding_mode: "env",
      secret_binding_status: "missing",
      secret_masked_value: null,
      secret_last_checked_at: "2025-06-01T08:43:00Z",
      secret_last_rotated_at: null,
      secret_last_rotated_by: null,
      updated_at: "2025-06-01T08:10:00Z",
      updated_by: "admin",
      models: [
        {
          model_id: "deepseek-chat",
          enabled: true,
          display_name: "DeepSeek Chat",
          context_window: 64000,
          max_output: 8192,
          base_url: "https://api.deepseek.com/v1",
          input_price_usd_per_million: null,
          output_price_usd_per_million: null,
          cache_read_price_usd_per_million: null,
          cache_write_price_usd_per_million: null,
          pricing_source: "unconfigured",
          pricing_updated_at: null,
          pricing_updated_by: null,
          updated_at: "2025-06-01T08:10:00Z",
          updated_by: "admin",
        },
      ],
    },
    {
      provider_id: "ollama",
      adapter_type: "openai_compatible",
      enabled: true,
      display_name: "Ollama",
      base_url_override: "http://localhost:11434/v1",
      secret_binding_mode: "runtime",
      secret_binding_status: "configured",
      secret_masked_value: null,
      secret_last_checked_at: "2025-06-01T08:42:00Z",
      secret_last_rotated_at: null,
      secret_last_rotated_by: null,
      updated_at: "2025-06-01T08:11:00Z",
      updated_by: "admin",
      models: [
        {
          model_id: "ollama/qwen2.5:14b",
          enabled: true,
          display_name: "Ollama Qwen2.5 14B",
          context_window: 32768,
          max_output: 4096,
          base_url: "http://localhost:11434/v1",
          input_price_usd_per_million: 0,
          output_price_usd_per_million: 0,
          cache_read_price_usd_per_million: null,
          cache_write_price_usd_per_million: null,
          pricing_source: "admin",
          pricing_updated_at: "2025-06-01T08:11:00Z",
          pricing_updated_by: "admin",
          updated_at: "2025-06-01T08:11:00Z",
          updated_by: "admin",
        },
      ],
    },
    {
      provider_id: "openai",
      adapter_type: "openai_compatible",
      enabled: false,
      display_name: "OpenAI",
      base_url_override: null,
      secret_binding_mode: "env",
      secret_binding_status: "unknown",
      secret_masked_value: null,
      secret_last_checked_at: null,
      secret_last_rotated_at: null,
      secret_last_rotated_by: null,
      updated_at: null,
      updated_by: null,
      models: [],
    },
  ],
  mockPlatformAiSettings: {
    default_profile: "balanced",
    role_defaults: {
      keeper: { profile: "premium" },
      scout: { profile: "economy" },
    },
    profiles: {
      economy: {
        model: "qwen-plus",
        provider: "qwen",
        max_tokens: 4096,
        temperature: 0.2,
      },
      balanced: {
        model: "qwen3-max",
        provider: "qwen",
        max_tokens: 4096,
        temperature: 0.3,
      },
      premium: {
        model: "claude-sonnet-4-6",
        provider: "anthropic",
        max_tokens: 8192,
        temperature: 0.2,
      },
    },
    updated_at: "2025-06-01T09:00:00Z",
    updated_by: "admin",
  },
  mockProjectAiSettings: {
    project_id: "proj-001",
    settings: {
      default_profile: "balanced",
      allowed_profiles: ["economy", "balanced", "premium"],
      role_overrides: {
        keeper: { profile: "premium" },
        scout: { profile: "economy" },
      },
    },
    available_profiles: {
      economy: {
        model: "qwen-plus",
        provider: "qwen",
        max_tokens: 4096,
        temperature: 0.2,
      },
      balanced: {
        model: "qwen3-max",
        provider: "qwen",
        max_tokens: 4096,
        temperature: 0.3,
      },
      premium: {
        model: "claude-sonnet-4-6",
        provider: "anthropic",
        max_tokens: 8192,
        temperature: 0.2,
      },
    },
    platform_default_profile: "balanced",
    platform_role_defaults: {
      keeper: { profile: "premium" },
      scout: { profile: "economy" },
    },
  },
  mockProjectSkillPolicy: {
    install_grants: {
      pm: {
        keeper: {
          allow_any: false,
          allow_override: false,
          allowed_skills: ["project-planner"],
        },
        scout: {
          allow_any: false,
          allow_override: false,
          allowed_skills: ["intent-classifier", "signal-detector"],
        },
      },
      admin: {
        keeper: {
          allow_any: true,
          allow_override: true,
          allowed_skills: [],
        },
        scout: {
          allow_any: true,
          allow_override: true,
          allowed_skills: [],
        },
      },
      system: {
        keeper: {
          allow_any: true,
          allow_override: true,
          allowed_skills: [],
        },
        scout: {
          allow_any: true,
          allow_override: true,
          allowed_skills: [],
        },
      },
    },
  },
  mockPlatformSkillUserPolicy: {
    operator_user_id: "pm-alice",
    catalog: {
      keeper: [
        {
          skill_name: "project-planner",
          version: "2.1.0",
          description: "Plan project work and maintain execution context.",
          source: "builtin",
        },
      ],
      scout: [
        {
          skill_name: "intent-classifier",
          version: "1.3.0",
          description: "Classify inbound messages for Scout routing.",
          source: "builtin",
        },
        {
          skill_name: "signal-detector",
          version: "1.2.0",
          description: "Detect useful project signals in channel traffic.",
          source: "builtin",
        },
      ],
    },
    install_grants: {
      keeper: {
        allow_any: false,
        allow_override: false,
        allowed_skills: ["project-planner"],
      },
      scout: {
        allow_any: false,
        allow_override: false,
        allowed_skills: ["intent-classifier", "signal-detector"],
      },
    },
  },
  mockProjectOperationalActionSettings: {
    packs: [
      {
        pack_id: "customer_signal_triage",
        display_name: "Customer Signal Triage",
        enabled: true,
        rule_count: 5,
        sample_signal_count: 1,
      },
      {
        pack_id: "policy_monitor",
        display_name: "Policy Monitor",
        enabled: true,
        rule_count: 4,
        sample_signal_count: 1,
      },
    ],
    policy: {
      approval_required: true,
      required_role: "pm",
      connector_mode: "local_record_only",
      external_writeback_enabled: false,
    },
    boundary_notes: [
      "Operational packs are project-configured and deterministic.",
      "The current connector mode is local_record_only; no external CRM, ticketing, chat, or policy system writeback is enabled.",
    ],
  },
  mockEffectiveAgentAiSettings: [
    {
      agent_id: "keeper:proj-001",
      project_id: "proj-001",
      role: "keeper",
      group_id: null,
      effective_profile: "premium",
      effective_source: "project_role_override",
      llm_config: {
        model: "claude-sonnet-4-6",
        provider: "anthropic",
        fallback_model: null,
        max_tokens: 8192,
        temperature: 0.2,
      },
      source_chain: [
        { layer: "platform_default", profile: "balanced", selected: false },
        { layer: "platform_role_default", profile: "premium", selected: false },
        { layer: "project_default", profile: "balanced", selected: false },
        { layer: "project_role_override", profile: "premium", selected: true },
      ],
    },
    {
      agent_id: "scout:proj-001:grp1",
      project_id: "proj-001",
      role: "scout",
      group_id: "oc_grp1",
      effective_profile: "economy",
      effective_source: "project_role_override",
      llm_config: {
        model: "qwen-plus",
        provider: "qwen",
        fallback_model: null,
        max_tokens: 4096,
        temperature: 0.2,
      },
      source_chain: [
        { layer: "platform_default", profile: "balanced", selected: false },
        { layer: "platform_role_default", profile: "economy", selected: false },
        { layer: "project_default", profile: "balanced", selected: false },
        { layer: "project_role_override", profile: "economy", selected: true },
      ],
    },
  ],
  mockPlatformExtensionEntitlements: [
    {
      extension_id: "blueprint.document.assistant",
      operator_user_id: "admin",
      rights: {
        can_assign: true,
        can_edit_local_copy: true,
        can_pin_version: true,
        can_upgrade_version: true,
        can_override_source: false,
        can_promote_shared: false,
      },
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:00:00Z",
      updated_by: "admin",
    },
    {
      extension_id: "bundle.document.assistant",
      operator_user_id: "admin",
      rights: {
        can_assign: true,
        can_edit_local_copy: true,
        can_pin_version: true,
        can_upgrade_version: true,
        can_override_source: false,
        can_promote_shared: false,
      },
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:00:00Z",
      updated_by: "admin",
    },
    {
      extension_id: "skill_pack.document.reader",
      operator_user_id: "admin",
      rights: {
        can_assign: true,
        can_edit_local_copy: true,
        can_pin_version: true,
        can_upgrade_version: true,
        can_override_source: false,
        can_promote_shared: false,
      },
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:00:00Z",
      updated_by: "admin",
    },
    {
      extension_id: "plugin.alpha",
      operator_user_id: "admin",
      rights: {
        can_assign: true,
        can_edit_local_copy: true,
        can_pin_version: true,
        can_upgrade_version: true,
        can_override_source: false,
        can_promote_shared: false,
      },
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:00:00Z",
      updated_by: "admin",
    },
  ],
  mockPlatformExtensionGovernance: [
    {
      extension_id: "blueprint.document.assistant",
      visibility: "published",
      entitled_operator_user_ids: [],
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:00:00Z",
      updated_by: "admin",
    },
    {
      extension_id: "bundle.document.assistant",
      visibility: "published",
      entitled_operator_user_ids: [],
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:00:00Z",
      updated_by: "admin",
    },
    {
      extension_id: "skill_pack.document.reader",
      visibility: "published",
      entitled_operator_user_ids: [],
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:00:00Z",
      updated_by: "admin",
    },
    {
      extension_id: "plugin.alpha",
      visibility: "published",
      entitled_operator_user_ids: [],
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:00:00Z",
      updated_by: "admin",
    },
    {
      extension_id: "plugin.beta",
      visibility: "internal",
      entitled_operator_user_ids: ["admin"],
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:00:00Z",
      updated_by: "admin",
    },
    {
      extension_id: "bundle.gamma",
      visibility: "hidden",
      entitled_operator_user_ids: [],
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:00:00Z",
      updated_by: "admin",
    },
  ],
  mockExtensionCatalog: [
    {
      extension_id: "blueprint.document.assistant",
      extension_type: "blueprint",
      version: "0.9.0",
      publisher: "openhive",
      display_name: "Document Assistant Blueprint",
      description: "Blueprint defaults for document-centric projects that need the first-party document assistant starter set.",
      source_type: "built_in",
      source_id: "builtin",
      trust_tier: "first_party",
      review_status: "first_party",
      runtime: "builtin",
      supported_channel_providers: ["feishu", "web_local"],
      capabilities_provided: [],
      capabilities_required: ["workspace.file.read"],
      install_ref: "/mock/extensions/builtin/blueprint-document-assistant/extension.yaml",
      docs_url: "/mock/extensions/builtin/blueprint-document-assistant/README.md",
    },
    {
      extension_id: "bundle.gamma",
      extension_type: "bundle",
      version: "2.3.0",
      publisher: "openhive-private",
      display_name: "Bundle Gamma",
      description: "Private bundle for operator playbooks and rollout rehearsals.",
      source_type: "private_registry",
      source_id: "private",
      trust_tier: "private_signed",
      review_status: "approved",
      runtime: "sandboxed_package",
      supported_channel_providers: ["wechat"],
      capabilities_provided: ["reports.generate"],
      capabilities_required: ["workspace.read"],
      install_ref: "/mock/extensions/private/bundle-gamma/extension.yaml",
      docs_url: "/mock/extensions/private/bundle-gamma/README.md",
    },
    {
      extension_id: "bundle.document.assistant",
      extension_type: "bundle",
      version: "0.9.0",
      publisher: "openhive",
      display_name: "Document Assistant Bundle",
      description: "First-party starter bundle for common local document-reading and summarization tasks.",
      source_type: "built_in",
      source_id: "builtin",
      trust_tier: "first_party",
      review_status: "first_party",
      runtime: "builtin",
      supported_channel_providers: ["feishu", "web_local"],
      capabilities_provided: [],
      capabilities_required: ["workspace.file.read"],
      install_ref: "/mock/extensions/builtin/bundle-document-assistant/extension.yaml",
      docs_url: "/mock/extensions/builtin/bundle-document-assistant/README.md",
    },
    {
      extension_id: "skill_pack.document.reader",
      extension_type: "skill_pack",
      version: "0.9.0",
      publisher: "openhive",
      display_name: "Document Reader Skills",
      description: "Read-only PDF, DOCX, and XLSX extraction skills for local document questions.",
      source_type: "built_in",
      source_id: "builtin",
      trust_tier: "first_party",
      review_status: "first_party",
      runtime: "builtin",
      supported_channel_providers: ["feishu", "web_local"],
      capabilities_provided: [],
      capabilities_required: ["workspace.file.read"],
      install_ref: "/mock/extensions/builtin/skill-pack-document-reader/extension.yaml",
      docs_url: "/mock/extensions/builtin/skill-pack-document-reader/README.md",
    },
    {
      extension_id: "plugin.alpha",
      extension_type: "plugin",
      version: "1.0.0",
      publisher: "openhive",
      display_name: "Plugin Alpha",
      description: "Built-in extension for marketplace previews.",
      source_type: "built_in",
      source_id: "builtin",
      trust_tier: "first_party",
      review_status: "first_party",
      runtime: "builtin",
      supported_channel_providers: ["feishu"],
      capabilities_provided: [],
      capabilities_required: [],
      install_ref: "/mock/extensions/builtin/plugin-alpha/extension.yaml",
      docs_url: "/mock/extensions/builtin/plugin-alpha/README.md",
    },
    {
      extension_id: "plugin.beta",
      extension_type: "plugin",
      version: "1.0.0",
      publisher: "openhive-community",
      display_name: "Plugin Beta",
      description: "Uploaded extension used by Extension Hub mocks.",
      source_type: "local_upload",
      source_id: "uploaded",
      trust_tier: "verified_public",
      review_status: "verified",
      runtime: "builtin",
      supported_channel_providers: ["feishu"],
      capabilities_provided: [],
      capabilities_required: [],
      install_ref: "/mock/extensions/uploaded/plugin-beta/extension.yaml",
      docs_url: null,
    },
  ],
  mockInstalledExtensions: [
    {
      extension_id: "plugin.alpha",
      version: "1.0.0",
      installed_from_source_id: "builtin",
      installed_from_source_type: "built_in",
      install_state: "installed",
      enabled: true,
      installed_at: "2025-06-01T08:00:00Z",
      installed_by: "admin",
      local_runtime_ref: "/mock/extensions/builtin/plugin-alpha/extension.yaml",
      error: null,
    },
  ],
  mockMarketplaceSources: [
    {
      source_id: "builtin",
      source_type: "built_in",
      display_name: "Built-in Extensions",
      base_url: null,
      enabled: true,
      priority: 10,
      requires_auth: false,
      last_sync_at: "2025-06-01T08:15:00Z",
      last_sync_status: "synced",
    },
    {
      source_id: "private",
      source_type: "private_registry",
      display_name: "Private Registry",
      base_url: "https://registry.example.test",
      enabled: true,
      priority: 40,
      requires_auth: true,
      last_sync_at: "2025-06-01T08:20:00Z",
      last_sync_status: "sync_failed",
    },
    {
      source_id: "uploaded",
      source_type: "local_upload",
      display_name: "Uploaded Packages",
      base_url: null,
      enabled: true,
      priority: 90,
      requires_auth: false,
      last_sync_at: null,
      last_sync_status: null,
    },
  ],
  mockQueenStatus: {
    agent_id: "queen:__platform__",
    current_status: "healthy",
    loaded_in_pool: true,
    active_agent_count: 4,
    silent_agent_count: 1,
    silent_keeper_count: 1,
    anomalies_in_latest_window: 2,
    restart_actions_in_latest_window: 1,
    last_heartbeat_at: "2025-06-01T09:07:00Z",
    last_finished_at: "2025-06-01T09:07:09Z",
    last_success_at: "2025-06-01T09:07:00Z",
    next_scheduled_run_at: "2025-06-01T10:07:00Z",
    last_duration_ms: 9123,
    latest_trace_id: "trace-queen-001",
    latest_error_message: null,
    failed_runs_last_12: 0,
    consecutive_healthy_runs: 2,
    last_non_healthy_at: null,
    last_failed_at: null,
    last_delayed_by_minutes: null,
    missed_runs_last_24h: 22,
  },
  mockQueenRuns: [
    {
      run_id: "queen-run-001",
      trace_id: "trace-queen-001",
      project_id: "__platform__",
      agent_id: "queen:__platform__",
      role: "queen",
      invocation_source: "scheduler",
      sender_name: "Scheduler",
      status: "completed",
      llm_calls: 1,
      tool_calls: 3,
      total_input_tokens: 230,
      total_output_tokens: 118,
      duration_ms: 9123,
      started_at: "2025-06-01T09:07:00Z",
      finished_at: "2025-06-01T09:07:09Z",
    },
    {
      run_id: "queen-run-000",
      trace_id: "trace-queen-000",
      project_id: "__platform__",
      agent_id: "queen:__platform__",
      role: "queen",
      invocation_source: "scheduler",
      sender_name: "Scheduler",
      status: "completed",
      llm_calls: 1,
      tool_calls: 2,
      total_input_tokens: 210,
      total_output_tokens: 91,
      duration_ms: 7440,
      started_at: "2025-06-01T08:07:00Z",
      finished_at: "2025-06-01T08:07:07Z",
    },
  ],
  mockQueenRunDetail: {
    run_id: "queen-run-001",
    trace_id: "trace-queen-001",
    project_id: "__platform__",
    agent_id: "queen:__platform__",
    role: "queen",
    invocation_source: "scheduler",
    sender_name: "Scheduler",
    status: "completed",
    llm_calls: 1,
    tool_calls: 3,
    total_input_tokens: 230,
    total_output_tokens: 118,
    duration_ms: 9123,
    started_at: "2025-06-01T09:07:00Z",
    finished_at: "2025-06-01T09:07:09Z",
    error_message: null,
    events: [
      {
        sequence_no: 1,
        category: "run",
        event_type: "run_started",
        payload: { sender: "Scheduler", invocation_source: "scheduler" },
        created_at: "2025-06-01T09:07:00Z",
      },
      {
        sequence_no: 2,
        category: "tool",
        event_type: "tool_called",
        payload: { tool_name: "check_platform_health" },
        created_at: "2025-06-01T09:07:02Z",
      },
    ],
    spans: [
      {
        span_id: "span-root",
        parent_span_id: null,
        operation: "agent.run",
        status: "ok",
        start_time: "2025-06-01T09:07:00Z",
        duration_ms: 9123,
        attributes: {},
      },
    ],
  },
  mockAuditEntries: [],
  mockTemplates: [
    {
      key: "starter-workspace",
      name: "Starter Workspace",
      description: "General-purpose starter project with neutral defaults",
    },
  ],
};

export const defaultMockDevTasks = STATIC_E2E_MOCKS.mockDevTasks;
export const defaultMockDevTaskArtifacts = STATIC_E2E_MOCKS.mockDevTaskArtifacts;
export const defaultMockDevTaskArtifactContents = STATIC_E2E_MOCKS.mockDevTaskArtifactContents;
export const defaultMockDevTaskRuntimeEvents = STATIC_E2E_MOCKS.mockDevTaskRuntimeEvents;

declare global {
  interface Window {
    __OPENHIVE_E2E_MOCKS__?: E2eMocks;
  }
}

const E2E_MOCKS_EVENT = "openhive:e2e-mocks-changed";

export function notifyE2eMocksChanged(): void {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(new Event(E2E_MOCKS_EVENT));
}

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
  notifyE2eMocksChanged();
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
