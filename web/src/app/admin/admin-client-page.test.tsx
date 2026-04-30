import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  ArchiveMaintenanceNotice,
  buildArchiveAuditHref,
  buildProviderCatalogUpdateRequest,
  buildProviderUsageWarnings,
  InviteCodesMobileList,
  normalizeArchiveMaintenanceNotice,
  OrphanedProjectsMobileList,
  QueenRunsMobileList,
  UsersMobileList,
} from "./admin-client-page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type {
  AIProviderEntry,
  AgentRunListItem,
  AuthorizedUser,
  InviteCodeInfo,
  OrphanedProjectInfo,
  PlatformAISettings,
} from "@/types/api";

const baseRun: AgentRunListItem = {
  run_id: "run-001",
  trace_id: "trace-001-very-long-value",
  project_id: "__platform__",
  agent_id: "queen:__platform__",
  role: "queen",
  invocation_source: "scheduler",
  sender_name: null,
  status: "failed",
  llm_calls: 4,
  tool_calls: 2,
  total_input_tokens: 1200,
  total_output_tokens: 300,
  duration_ms: 4200,
  started_at: "2026-04-10T09:00:00Z",
  finished_at: "2026-04-10T09:00:05Z",
};

const baseUser: AuthorizedUser = {
  username: "pm_viewer",
  role: "pm",
  status: "pending_activation",
  activation_expires_at: "2026-04-12T09:00:00Z",
  feishu_user_id: "ou_very_long_user_identifier",
  invited_by: "admin",
  created_at: "2026-04-10T09:00:00Z",
};

const baseCode: InviteCodeInfo = {
  code: "INVITE-1234",
  created_by: "admin",
  used_by: null,
  used_at: null,
  expires_at: "2026-04-12T09:00:00Z",
  status: "active",
};

const baseOrphanedProject: OrphanedProjectInfo = {
  project_id: "proj_orphaned_001",
  project_name: "BG08 Local Proof",
  pm_user_id: "admin",
  config_path: "projects/bg08_local_proof_177676801/config.yaml",
  created_at: "2026-04-18T08:10:00Z",
};

const baseProviderCatalog: AIProviderEntry[] = [
  {
    provider_id: "qwen",
    adapter_type: "openai_compatible",
    enabled: true,
    display_name: "Qwen",
    base_url_override: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    secret_binding_mode: "env",
    secret_binding_status: "bound",
    secret_masked_value: null,
    secret_last_checked_at: "2026-04-10T09:00:00Z",
    secret_last_rotated_at: null,
    secret_last_rotated_by: null,
    updated_at: "2026-04-10T09:00:00Z",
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
        updated_at: "2026-04-10T09:00:00Z",
        updated_by: "admin",
      },
      {
        model_id: "qwen3-max",
        enabled: false,
        display_name: "Qwen3 Max",
        context_window: 131072,
        max_output: 8192,
        base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
        input_price_usd_per_million: 1.6,
        output_price_usd_per_million: 6.4,
        cache_read_price_usd_per_million: null,
        cache_write_price_usd_per_million: null,
        pricing_source: "default",
        pricing_updated_at: "2026-04-10T09:00:00Z",
        pricing_updated_by: "system",
        updated_at: "2026-04-10T09:00:00Z",
        updated_by: "admin",
      },
    ],
  },
];

const basePlatformSettings: PlatformAISettings = {
  default_profile: "balanced",
  role_defaults: {
    keeper: { profile: "balanced" },
  },
  profiles: {
    balanced: {
      model: "qwen3-max",
      provider: "qwen",
      max_tokens: 4096,
      temperature: 0.2,
    },
    economy: {
      model: "qwen-plus",
      provider: "qwen",
      max_tokens: 2048,
      temperature: 0.1,
    },
  },
  updated_at: "2026-04-10T09:00:00Z",
  updated_by: "admin",
};

function renderWithDashboardLanguage(ui: ReactElement) {
  return render(
    <DashboardLanguageProvider>
      {ui}
    </DashboardLanguageProvider>,
  );
}

describe("QueenRunsMobileList", () => {
  it("renders compact mobile cards with summary metadata and active state copy", async () => {
    const onSelectRun = vi.fn();
    renderWithDashboardLanguage(
      <QueenRunsMobileList
        runs={[baseRun]}
        activeRunId={null}
        onSelectRun={onSelectRun}
      />,
    );

    expect(screen.getByText("Queen run")).toBeInTheDocument();
    expect(screen.getByText("Duration")).toBeInTheDocument();
    expect(screen.getByText("Usage")).toBeInTheDocument();
    expect(screen.getByText("Open details")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button"));
    expect(onSelectRun).toHaveBeenCalledWith(baseRun.run_id);
  });
});

describe("UsersMobileList", () => {
  it("renders wrapped metadata cards and full-width action buttons", () => {
    renderWithDashboardLanguage(
      <UsersMobileList
        users={[baseUser]}
        onBind={vi.fn()}
        onReset={vi.fn()}
        onReissue={vi.fn()}
        onStatusChange={vi.fn()}
        reissuingUsername={null}
        updatingStatusUsername={null}
      />,
    );

    expect(screen.getByText("Authorized user")).toBeInTheDocument();
    expect(screen.getByText("Identity")).toBeInTheDocument();
    expect(screen.getByText("Invited by")).toBeInTheDocument();

    const bindButton = screen.getByRole("button", { name: "Edit external ID" });
    expect(bindButton).toHaveClass("w-full");
    expect(bindButton).toHaveClass("justify-center");

    const reissueButton = screen.getByRole("button", { name: "Reissue Activation" });
    expect(reissueButton).toHaveClass("sm:col-span-2");

    const disableButton = screen.getByRole("button", { name: "Disable" });
    expect(disableButton).toHaveClass("sm:col-span-2");
  });
});

describe("InviteCodesMobileList", () => {
  it("renders invitation metadata cards and a full-width copy action", () => {
    renderWithDashboardLanguage(
      <InviteCodesMobileList
        codes={[baseCode]}
        copiedCommandCode={null}
        copyErrorCode={null}
        onCopy={vi.fn()}
      />,
    );

    expect(screen.getByText("Invite code")).toBeInTheDocument();
    expect(screen.getByText("Expires")).toBeInTheDocument();
    expect(screen.getByText("Used by")).toBeInTheDocument();

    const copyButton = screen.getByRole("button", { name: "Copy Command" });
    expect(copyButton).toHaveClass("w-full");
    expect(copyButton).toHaveClass("justify-center");
  });
});

describe("OrphanedProjectsMobileList", () => {
  it("renders orphaned runtime projects as stacked mobile cards", () => {
    renderWithDashboardLanguage(
      <OrphanedProjectsMobileList projects={[baseOrphanedProject]} />,
    );

    expect(screen.getByText(baseOrphanedProject.project_name)).toBeInTheDocument();
    expect(screen.getByText(baseOrphanedProject.project_id)).toHaveClass("break-all");
    expect(screen.getByText("Config path")).toBeInTheDocument();
    expect(screen.getByText(baseOrphanedProject.config_path)).toBeInTheDocument();
  });
});

describe("provider catalog helpers", () => {
  it("builds a full snapshot payload for provider updates", () => {
    expect(buildProviderCatalogUpdateRequest(baseProviderCatalog)).toEqual({
      providers: [
        {
          provider_id: "qwen",
          enabled: true,
          display_name: "Qwen",
          base_url_override: "https://dashscope.aliyuncs.com/compatible-mode/v1",
          models: [
            {
              model_id: "qwen-plus",
              enabled: true,
              display_name: "Qwen Plus",
              input_price_usd_per_million: null,
              output_price_usd_per_million: null,
              cache_read_price_usd_per_million: null,
              cache_write_price_usd_per_million: null,
            },
            {
              model_id: "qwen3-max",
              enabled: false,
              display_name: "Qwen3 Max",
              input_price_usd_per_million: 1.6,
              output_price_usd_per_million: 6.4,
              cache_read_price_usd_per_million: null,
              cache_write_price_usd_per_million: null,
            },
          ],
        },
      ],
    });
  });

  it("warns when disabled providers or models are still referenced by active profiles", () => {
    const warnings = buildProviderUsageWarnings([
      {
        ...baseProviderCatalog[0],
        enabled: false,
      },
    ], basePlatformSettings);

    expect(warnings).toEqual([
      {
        providerId: "qwen",
        providerDisplayName: "Qwen",
        disabledProviderProfiles: ["balanced", "economy"],
        disabledModels: [
          {
            modelId: "qwen3-max",
            modelDisplayName: "Qwen3 Max",
            profiles: ["balanced"],
          },
        ],
      },
    ]);
  });
});


describe("archive maintenance helpers", () => {
  it("normalizes archive results and builds a scoped audit link", () => {
    const notice = normalizeArchiveMaintenanceNotice({
      archived_projects: [{
        project_id: baseOrphanedProject.project_id,
        project_name: baseOrphanedProject.project_name,
      }],
      skipped_projects: [{
        project_id: "proj_active_002",
        project_name: "Recovered Runtime",
        reason: "runtime_config_present",
        message: "Runtime config is present again, so archival is no longer required.",
      }],
      archived_project_ids: [baseOrphanedProject.project_id],
      skipped_project_ids: ["proj_active_002"],
      audit_change_id: "77",
      audit_agent_id: "gateway:admin-orphaned-projects",
    });

    expect(buildArchiveAuditHref(notice)).toBe(
      "/audit?scope=platform&agent=gateway%3Aadmin-orphaned-projects&changeId=77",
    );
  });

  it("renders inspect and audit actions for archived project results", () => {
    renderWithDashboardLanguage(
      <ArchiveMaintenanceNotice notice={{
        archivedProjects: [{
          project_id: baseOrphanedProject.project_id,
          project_name: baseOrphanedProject.project_name,
        }],
        skippedProjects: [{
          project_id: "proj_active_002",
          project_name: "Recovered Runtime",
          reason: "runtime_config_present",
          message: "Runtime config is present again, so archival is no longer required.",
        }],
        auditChangeId: "77",
        auditAgentId: "gateway:admin-orphaned-projects",
      }} />,
    );

    expect(screen.getByRole("link", { name: "Inspect archived project" })).toHaveAttribute(
      "href",
      `/projects/${baseOrphanedProject.project_id}`,
    );
    expect(screen.getByRole("link", { name: "Open platform audit" })).toHaveAttribute(
      "href",
      "/audit?scope=platform&agent=gateway%3Aadmin-orphaned-projects&changeId=77",
    );
    expect(screen.getByText("Runtime config is present again, so archival is no longer required.")).toBeInTheDocument();
  });
});
