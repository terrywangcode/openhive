/**
 * Gateway API client for OpenHive Dashboard.
 *
 * Provides type-safe access to all backend endpoints with unified
 * error handling and cookie-based authentication.
 *
 * All components must use these functions — no raw fetch() in components.
 */

import type {
  AIModelCatalogEntry,
  AIProviderCatalogResponse,
  AIProviderCatalogUpdateRequest,
  AIProviderEntry,
  AIProviderSecretWriteRequest,
  ChangeDecisionRequest,
  ChangeDecisionResult,
  EffectiveAgentAISettings,
  ProjectEffectiveAISettingsSummary,
  InstalledSkillAssignmentInfo,
  PlatformAISettings,
  ProjectAISettings,
  ProjectAISettingsResponse,
  ProjectConnectorSettingsInfo,
  ProjectEntityAliasCreateRequest,
  ProjectEntityAliasRecord,
  ProjectEntityCreateRequest,
  ProjectEntityPage,
  ProjectEntityRecord,
  ProjectEntityUpdateRequest,
  ProjectInstalledSkillContentInfo,
  ProjectInstalledSkillContentUpdateRequest,
  ProjectSkillCatalogItem,
  ProjectSkillCatalogResponse,
  ProjectSkillInstallRequest,
  ProjectSkillInstallResponse,
  ProjectSkillRemoveRequest,
  ProjectSkillRemoveResponse,
  ProjectSkillUpgradeRequest,
  ProjectSkillUpgradeResponse,
  ProjectSkillPolicyInfo,
  ProjectSkillPolicyUpdateRequest,
  PlatformSkillUserPolicyInfo,
  PlatformSkillUserPolicyUpdateRequest,
  AddUserRequest,
  AddUserResponse,
  ActivateAccountRequest,
  ActivateAccountResponse,
  ArchiveOrphanedProjectsRequest,
  ArchiveOrphanedProjectsResponse,
  AssignExtensionRequest,
  ActivationStatusResponse,
  AgentRunDetail,
  AgentRunListItem,
  AgentRunPage,
  AuthorizedUser,
  ChangePasswordRequest,
  ChangeRecordPage,
  ChannelInfo,
  ConnectorInstallationRecord,
  ConnectorInstallationRequest,
  ConnectorTargetBindingCreateRequest,
  ConnectorTargetBindingRecord,
  ConnectorTargetBindingUpdateRequest,
  ConversationMessagePage,
  ConversationSessionDetail,
  ConversationSessionListItem,
  CreateLocalChatRoomRequest,
  BindExistingAccountRequest,
  BindExistingAccountResponse,
  CreateChannelRequest,
  CreateInviteCodeRequest,
  CreateProjectRequest,
  CreateScoutRequest,
  DevTaskRuntimeEventPage,
  ExtensionCatalogRecord,
  InstallExtensionRequest,
  InstallExtensionResponse,
  ListExtensionCatalogResponse,
  ListInstalledExtensionsResponse,
  ListMarketplaceSourcesResponse,
  ListAuthorizedProjectExtensionsResponse,
  ListPlatformExtensionEntitlementsResponse,
  ListPlatformExtensionGovernanceResponse,
  ListVisibleExtensionCatalogResponse,
  UpdateScoutRequest,
  CurrentUser,
  SignalRecord,
  SkillEvolutionCandidate,
  SkillEvolutionDecisionRequest,
  SkillEvolutionDecisionResult,
  SkillEvolutionQueueSummary,
  InviteCodeInfo,
  JsonMap,
  KeeperPairingCodeInfo,
  LocalChatRoomDetail,
  LocalChatRoomSummary,
  LoginRequest,
  MetricsData,
  OperationalActionExecutionPage,
  OperationalActionProposalPage,
  OperationalActionProposalRecord,
  OperationalActionWorkRunIntent,
  OperationalExecutionRetryRequest,
  OperationalFindingPage,
  OperationalOutcomeRecord,
  OperationalOutcomeUpdateRequest,
  OperationalPackInstallRequest,
  OperationalPackInstallationRecord,
  OperationalPackInstallationUpdateRequest,
  ProjectOperationalActionSettingsInfo,
  ProjectOperationalActionSettingsUpdateRequest,
  OrphanedProjectInfo,
  PlatformHealth,
  PostLocalChatRoomMessageRequest,
  PostRunReviewCandidate,
  PostRunReviewDecisionRequest,
  PostRunReviewDecisionResult,
  PostRunReviewQueueSummary,
  PostSessionMessageRequest,
  PlatformExtensionEntitlementRecord,
  PlatformExtensionEntitlementRights,
  ProjectExtensionAssignment,
  PlatformExtensionGovernanceRecord,
  ProjectDetail,
  PromptCandidateUpdateRequest,
  PromptCandidateUpdateResponse,
  PromptReviewConfig,
  PromptShadowRunResponse,
  PromptTestRecord,
  ResetPasswordRequest,
  ReissueActivationResponse,
  SourceBindingCreateRequest,
  SourceBindingRecord,
  SourceBindingUpdateRequest,
  RuntimeApprovalResumeRequest,
  RuntimeApprovalResumeResponse,
  UpdateUserStatusRequest,
  UpdateUserStatusResponse,
  ProjectSummary,
  QueenMonitorStatus,
  ScoutInfo,
  SetExtensionEnabledRequest,
  SetExtensionEnabledResponse,
  TemplateInfo,
  TestChannelRequest,
  TestChannelResponse,
  TokenUsageDayRow,
  TokenUsageScopeRow,
  TraceDetail,
  TraceListItem,
  UnassignExtensionRequest,
  UpdatePlatformExtensionEntitlementRequest,
  UpdateExtensionAssignmentVersionRequest,
  UpdateExtensionAssignmentVersionResponse,
  UpdatePlatformExtensionGovernanceRequest,
  packages__shared__api_types__DevTaskApprovalRequest as DevTaskApprovalRequest,
  packages__shared__api_types__DevTaskArtifactContent as DevTaskArtifactContent,
  packages__shared__api_types__DevTaskArtifactInfo as DevTaskArtifactInfo,
  DevTaskCreateRequest as ProjectDevTaskCreateRequest,
  packages__shared__api_types__DevTaskInfo as ProjectDevTaskInfo,
  UpdateUserFeishuBindingRequest,
  UpdateChannelRequest,
  WorkRunArtifactContent,
  WorkRunArtifactInfo,
  WorkRunCreateRequest,
  WorkRunInfo,
  WorkRunReviewRequest,
  WorkRunRuntimeEventPage,
} from "@/types/api";
import { createApiClient } from "@/lib/api-client";
import {
  getE2eMocks,
  notifyE2eMocksChanged,
  setE2eAuthenticated,
  type E2eMocks,
} from "@/lib/e2e-mocks";
import {
  createInstalledExtensionRecord,
  filterExtensionCatalog,
  parseBooleanQueryParam,
  setInstalledExtensionEnabled,
  upsertInstalledExtension,
} from "@/lib/extensions-hub";

// Use relative URL in browser and let the Next.js proxy forward same-origin requests to Gateway.
// Can be overridden via NEXT_PUBLIC_API_URL for server-side or custom deployments.
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

function cloneMock<T>(value: T): T {
  return structuredClone(value);
}

function defaultPlatformExtensionEntitlementRights(): PlatformExtensionEntitlementRights {
  return {
    can_assign: true,
    can_edit_local_copy: true,
    can_pin_version: true,
    can_upgrade_version: true,
    can_override_source: false,
    can_promote_shared: false,
  };
}

function normalizePlatformExtensionEntitlementRights(
  rights: PlatformExtensionEntitlementRights | undefined,
): PlatformExtensionEntitlementRights {
  const defaults = defaultPlatformExtensionEntitlementRights();
  return {
    can_assign: rights?.can_assign ?? defaults.can_assign,
    can_edit_local_copy: rights?.can_edit_local_copy ?? defaults.can_edit_local_copy,
    can_pin_version: rights?.can_pin_version ?? defaults.can_pin_version,
    can_upgrade_version: rights?.can_upgrade_version ?? defaults.can_upgrade_version,
    can_override_source: rights?.can_override_source ?? defaults.can_override_source,
    can_promote_shared: rights?.can_promote_shared ?? defaults.can_promote_shared,
  };
}

function buildImplicitAdminEntitlement(extensionId: string, operatorUserId: string): PlatformExtensionEntitlementRecord {
  const now = new Date().toISOString();
  return {
    extension_id: extensionId,
    operator_user_id: operatorUserId,
    rights: {
      ...defaultPlatformExtensionEntitlementRights(),
      can_override_source: true,
      can_promote_shared: true,
    },
    created_at: now,
    updated_at: now,
    updated_by: "system",
  };
}

function buildSessionListItem(session: ConversationSessionDetail): ConversationSessionListItem {
  return {
    session_id: session.session_id,
    project_id: session.project_id,
    agent_id: session.agent_id,
    agent_role: session.agent_role,
    source: session.source,
    counterparty_id: session.counterparty_id,
    counterparty_name: session.counterparty_name,
    group_id: session.group_id,
    status: session.status,
    message_count: session.message_count,
    started_at: session.started_at,
    last_message_at: session.last_message_at,
    last_trace_id: session.last_trace_id,
  };
}

function buildRoomSummary(room: LocalChatRoomDetail): LocalChatRoomSummary {
  return {
    room_id: room.room_id,
    project_id: room.project_id,
    room_name: room.room_name,
    scout_agent_id: room.scout_agent_id,
    source: room.source,
    transcript_session_id: room.transcript_session_id,
    message_count: room.message_count,
    last_trace_id: room.last_trace_id,
    last_message_at: room.last_message_at,
    created_at: room.created_at,
  };
}

function artifactManifestFromDevTask(task: ProjectDevTaskInfo): JsonMap {
  const manifest: JsonMap = {};
  if (task.patch_manifest) {
    manifest.patch = task.patch_manifest;
  }
  if (task.test_summary) {
    manifest.test_summary = task.test_summary;
  }
  if (task.result_summary) {
    manifest.summary = task.result_summary;
  }
  if (task.target_paths?.length) {
    manifest.target_paths = task.target_paths;
  }
  return manifest;
}

function reviewStatusFromDevTask(task: ProjectDevTaskInfo): string {
  if (task.status === "awaiting_approval") {
    return "awaiting_review";
  }
  if (task.status === "applied" || task.status === "approved") {
    return "accepted";
  }
  if (task.status === "rejected") {
    return "rejected";
  }
  if (["completed", "failed", "cancelled", "stale"].includes(task.status)) {
    return task.status;
  }
  return "not_ready";
}

function workRunFromDevTask(task: ProjectDevTaskInfo): WorkRunInfo {
  return {
    work_run_id: task.id,
    project_id: task.project_id,
    requested_by: task.requested_by,
    requested_via_agent_id: task.requested_via_agent_id,
    backend: task.backend,
    run_kind: task.task_type,
    status: task.status,
    review_status: reviewStatusFromDevTask(task),
    network_mode: task.network_mode,
    recipe_id: task.recipe_id ?? null,
    execution_profile_id: task.execution_profile_id ?? null,
    workspace_path: task.workspace_path ?? null,
    target_paths: task.target_paths ?? [],
    prompt: task.prompt,
    acceptance_criteria: task.acceptance_criteria ?? [],
    execution_intent: task.execution_intent ?? {},
    result_summary: task.result_summary,
    artifact_manifest: artifactManifestFromDevTask(task),
    created_at: task.created_at,
    started_at: task.started_at ?? null,
    finished_at: task.finished_at ?? null,
    latest_event: task.latest_event ?? null,
    runtime: task.runtime ?? null,
  };
}

function devTaskFromWorkRunRequest(request: WorkRunCreateRequest, taskId: string, createdAt: string): ProjectDevTaskInfo {
  return {
    id: taskId,
    project_id: request.project_id,
    requested_by: request.requested_by,
    requested_via_agent_id: request.requested_via_agent_id,
    backend: request.backend,
    task_type: request.run_kind,
    status: "queued",
    network_mode: request.network_mode ?? "disabled",
    recipe_id: request.recipe_id ?? null,
    execution_profile_id: request.execution_profile_id ?? null,
    workspace_path: request.workspace_path ?? null,
    target_paths: request.target_paths ?? [],
    prompt: request.prompt,
    acceptance_criteria: request.acceptance_criteria ?? [],
    execution_intent: request.execution_intent ?? {},
    result_summary: null,
    patch_manifest: null,
    test_summary: null,
    created_at: createdAt,
    started_at: null,
    finished_at: null,
    latest_event: {
      id: 1,
      event_type: "queued",
      payload: { status: "queued" },
      created_at: createdAt,
    },
    runtime: null,
  };
}

function workRunArtifactFromDevTaskArtifact(artifact: DevTaskArtifactInfo): WorkRunArtifactInfo {
  return {
    artifact_id: artifact.artifact_id,
    artifact_kind: artifact.kind,
    path: artifact.path,
    size_bytes: artifact.size_bytes,
    summary: artifact.summary ?? null,
    metadata: artifact.metadata ?? {},
  };
}

function workRunArtifactContentFromDevTaskContent(content: DevTaskArtifactContent): WorkRunArtifactContent {
  return {
    artifact_id: content.artifact_id,
    artifact_kind: content.kind,
    encoding: content.encoding,
    content: content.content,
    size_bytes: content.size_bytes,
    metadata: content.metadata ?? {},
  };
}

function nextMockTimestamp(index: number): string {
  const base = Date.parse("2025-06-01T12:00:00Z");
  return new Date(base + index * 1000).toISOString();
}

function flattenProviderCatalogToModels(providers: AIProviderEntry[]): AIModelCatalogEntry[] {
  return providers
    .flatMap((provider) => (provider.models ?? []).map((model) => ({
      model_id: model.model_id,
      provider: provider.provider_id,
      context_window: model.context_window ?? 0,
      max_output: model.max_output ?? 0,
      display_name: model.display_name ?? null,
      base_url: provider.base_url_override ?? model.base_url ?? null,
      enabled: model.enabled ?? true,
      provider_enabled: provider.enabled ?? true,
    } satisfies AIModelCatalogEntry)))
    .sort((left, right) => left.provider.localeCompare(right.provider) || left.model_id.localeCompare(right.model_id));
}

function applyProviderCatalogUpdate(
  currentProviders: AIProviderEntry[],
  request: AIProviderCatalogUpdateRequest,
): AIProviderEntry[] {
  const currentById = new Map(currentProviders.map((provider) => [provider.provider_id, provider]));
  const updatedAt = new Date().toISOString();

  return (request.providers ?? [])
    .map((providerUpdate) => {
      const currentProvider = currentById.get(providerUpdate.provider_id);
      const currentModels = new Map((currentProvider?.models ?? []).map((model) => [model.model_id, model]));

      return {
        provider_id: providerUpdate.provider_id,
        adapter_type: currentProvider?.adapter_type ?? providerUpdate.provider_id,
        enabled: providerUpdate.enabled ?? true,
        display_name: providerUpdate.display_name,
        base_url_override: providerUpdate.base_url_override ?? null,
        secret_binding_mode: currentProvider?.secret_binding_mode ?? "env",
        secret_binding_status: currentProvider?.secret_binding_status ?? "unknown",
        secret_last_checked_at: currentProvider?.secret_last_checked_at ?? null,
        updated_at: updatedAt,
        updated_by: "admin",
        models: (providerUpdate.models ?? []).map((modelUpdate) => {
          const currentModel = currentModels.get(modelUpdate.model_id);
          return {
            model_id: modelUpdate.model_id,
            enabled: modelUpdate.enabled ?? true,
            display_name: modelUpdate.display_name ?? currentModel?.display_name ?? null,
            context_window: currentModel?.context_window ?? null,
            max_output: currentModel?.max_output ?? null,
            base_url: currentModel?.base_url ?? null,
            input_price_usd_per_million: modelUpdate.input_price_usd_per_million ?? null,
            output_price_usd_per_million: modelUpdate.output_price_usd_per_million ?? null,
            cache_read_price_usd_per_million: modelUpdate.cache_read_price_usd_per_million ?? null,
            cache_write_price_usd_per_million: modelUpdate.cache_write_price_usd_per_million ?? null,
            pricing_source: deriveMockPricingSource(modelUpdate),
            pricing_updated_at: updatedAt,
            pricing_updated_by: "admin",
            updated_at: updatedAt,
            updated_by: "admin",
          };
        }),
      } satisfies AIProviderEntry;
    })
    .sort((left, right) => left.provider_id.localeCompare(right.provider_id));
}

function deriveMockPricingSource(modelUpdate: {
  input_price_usd_per_million?: number | null;
  output_price_usd_per_million?: number | null;
  cache_read_price_usd_per_million?: number | null;
  cache_write_price_usd_per_million?: number | null;
}): "admin" | "unconfigured" {
  if (
    modelUpdate.input_price_usd_per_million == null
    && modelUpdate.output_price_usd_per_million == null
    && modelUpdate.cache_read_price_usd_per_million == null
    && modelUpdate.cache_write_price_usd_per_million == null
  ) {
    return "unconfigured";
  }
  return "admin";
}

function applyProviderSecretStateUpdate(
  currentProviders: AIProviderEntry[],
  providerId: string,
  updater: (provider: AIProviderEntry, updatedAt: string) => AIProviderEntry,
): AIProviderEntry {
  const updatedAt = new Date().toISOString();
  const currentProvider = currentProviders.find((provider) => provider.provider_id === providerId);
  if (!currentProvider) {
    throw new ApiError(404, `Unknown provider: ${providerId}`);
  }
  return updater(currentProvider, updatedAt);
}

const MOCK_ROLE_COMPATIBLE_SKILLS: Record<"keeper" | "scout", ProjectSkillCatalogItem[]> = {
  keeper: [
    {
      skill_name: "project-planner",
      version: "2.0.0",
      source: "project-local",
      description: "Plan and track multi-step Keeper workflows.",
      compatible_agent_roles: ["keeper"],
    },
    {
      skill_name: "release-checklist",
      version: "1.4.0",
      source: "builtin",
      description: "Run release-readiness review steps for project operations.",
      compatible_agent_roles: ["keeper"],
    },
  ],
  scout: [
    {
      skill_name: "intent-classifier",
      version: "1.0.0",
      source: "builtin",
      description: "Classify incoming messages into routing intents.",
      compatible_agent_roles: ["scout"],
    },
    {
      skill_name: "signal-detector",
      version: "1.2.0",
      source: "project-local",
      description: "Detect actionable workflow signals in Scout message streams.",
      compatible_agent_roles: ["scout"],
    },
    {
      skill_name: "data-query-basic",
      version: "1.1.0",
      source: "builtin",
      description: "Run bounded project data lookups for Scout group requests.",
      compatible_agent_roles: ["scout"],
    },
  ],
};

const STARTER_DOCUMENT_SKILLS = [
  "document-reader-pdf",
  "document-reader-docx",
  "document-reader-xlsx",
] as const;

const STARTER_EXTENSION_SKILL_NAMES: Record<string, readonly string[]> = {
  "skill_pack.document.reader": STARTER_DOCUMENT_SKILLS,
  "bundle.document.assistant": STARTER_DOCUMENT_SKILLS,
  "blueprint.document.assistant": STARTER_DOCUMENT_SKILLS,
};

function normalizeMockAllowedSkills(skillNames: string[] | undefined): string[] {
  const seen = new Set<string>();
  const normalized: string[] = [];
  for (const value of skillNames ?? []) {
    const trimmed = value.trim();
    if (!trimmed || seen.has(trimmed)) {
      continue;
    }
    seen.add(trimmed);
    normalized.push(trimmed);
  }
  return normalized;
}

function buildMockSkillCatalog(
  policy: ProjectSkillPolicyInfo,
  {
    actorRole,
    targetRole,
  }: {
    actorRole: "pm" | "admin" | "system";
    targetRole: "keeper" | "scout";
  },
): ProjectSkillCatalogResponse {
  const grant = policy.install_grants[actorRole][targetRole];
  const allItems = MOCK_ROLE_COMPATIBLE_SKILLS[targetRole];
  const items = grant.allow_any
    ? allItems
    : allItems.filter((item) => normalizeMockAllowedSkills(grant.allowed_skills).includes(item.skill_name));
  return {
    actor_role: actorRole,
    target_agent_role: targetRole,
    items: cloneMock(items),
    total: items.length,
  };
}

function getMockKeeperAssignments(projectDetail: ProjectDetail): InstalledSkillAssignmentInfo[] {
  const assignments = projectDetail.keeper_skill_assignments;
  if (assignments && assignments.length > 0) {
    return cloneMock(assignments);
  }
  return (projectDetail.keeper_installed_skills ?? []).map((name) => ({
    name,
    version: "1.0.0",
    source: "builtin",
  }));
}

function getMockScoutAssignments(projectDetail: ProjectDetail, index: number): InstalledSkillAssignmentInfo[] {
  const scout = projectDetail.scouts[index];
  if (!scout) {
    return [];
  }
  if (scout.installed_skill_assignments && scout.installed_skill_assignments.length > 0) {
    return cloneMock(scout.installed_skill_assignments);
  }
  return (scout.installed_skills ?? []).map((name) => ({
    name,
    version: "1.0.0",
    source: "builtin",
  }));
}

type MockSkillTarget = {
  agentId: string;
  role: "keeper" | "scout";
  groupId: string | null;
  scoutIndex: number | null;
};

function getMockKeeperAgentId(projectDetail: ProjectDetail): string {
  return projectDetail.agents.find((agent) => agent.agent_type === "keeper")?.agent_id ?? `keeper:${projectDetail.project_id}`;
}

function resolveMockSkillTarget(
  projectDetail: ProjectDetail,
  request: {
    target_agent_id?: string | null;
    target_agent_role?: "keeper" | "scout" | null;
    group_id?: string | null;
  },
): MockSkillTarget | null {
  if (request.target_agent_id) {
    const keeperAgentId = getMockKeeperAgentId(projectDetail);
    if (request.target_agent_id === keeperAgentId) {
      return { agentId: keeperAgentId, role: "keeper", groupId: null, scoutIndex: null };
    }
    const scoutIndex = projectDetail.scouts.findIndex((scout) => scout.agent_id === request.target_agent_id);
    if (scoutIndex !== -1) {
      const scout = projectDetail.scouts[scoutIndex];
      return {
        agentId: scout.agent_id,
        role: "scout",
        groupId: scout.group_id,
        scoutIndex,
      };
    }
    return null;
  }

  if (request.target_agent_role === "keeper") {
    return {
      agentId: getMockKeeperAgentId(projectDetail),
      role: "keeper",
      groupId: null,
      scoutIndex: null,
    };
  }

  if (request.target_agent_role === "scout" && request.group_id) {
    const scoutIndex = projectDetail.scouts.findIndex((scout) => scout.group_id === request.group_id);
    if (scoutIndex !== -1) {
      const scout = projectDetail.scouts[scoutIndex];
      return {
        agentId: scout.agent_id,
        role: "scout",
        groupId: scout.group_id,
        scoutIndex,
      };
    }
  }

  return null;
}

function buildMockLocalSkillPath(agentId: string, runtimeName: string): string {
  return `agents/${agentId.replaceAll(":", "__")}/skills/${runtimeName}`;
}

function buildMockInstalledSkillContentKey(agentId: string, skillName: string): string {
  return `${agentId}::${skillName}`;
}

function buildMockInstalledSkillMarkdown(skillName: string, version: string): string {
  return `---
name: ${skillName}
version: ${version}
description: ${skillName}
skill_type: handler
---
`;
}

function buildMockInstalledSkillScript(skillName: string): string {
  return `import json, sys
json.load(sys.stdin)
json.dump({"result": {"reply": "${skillName} ready"}, "error": None}, sys.stdout)
`;
}

function getMockInstalledSkillContent(
  mocks: E2eMocks,
  target: MockSkillTarget,
  assignment: InstalledSkillAssignmentInfo,
): ProjectInstalledSkillContentInfo {
  const key = buildMockInstalledSkillContentKey(target.agentId, assignment.name);
  const existing = mocks.mockInstalledSkillContents[key] ?? {
    skill_markdown: buildMockInstalledSkillMarkdown(assignment.template_name ?? assignment.name, assignment.version ?? "1.0.0"),
    script_content: buildMockInstalledSkillScript(assignment.name),
  };
  return {
    target_agent_id: target.agentId,
    target_agent_role: target.role,
    group_id: target.groupId,
    skill_name: assignment.name,
    template_name: assignment.template_name ?? null,
    version: assignment.version ?? "1.0.0",
    source: assignment.source ?? "builtin",
    local_path: assignment.local_path ?? buildMockLocalSkillPath(target.agentId, assignment.name),
    local_state: assignment.local_state ?? "clean",
    skill_markdown: existing.skill_markdown,
    script_content: existing.script_content,
  };
}

function setMockInstalledSkillContent(
  mocks: E2eMocks,
  target: MockSkillTarget,
  assignment: InstalledSkillAssignmentInfo,
  content: { skill_markdown: string; script_content: string },
): void {
  mocks.mockInstalledSkillContents = {
    ...mocks.mockInstalledSkillContents,
    [buildMockInstalledSkillContentKey(target.agentId, assignment.name)]: content,
  };
}

function removeMockInstalledSkillContent(
  mocks: E2eMocks,
  target: MockSkillTarget,
  skillName: string,
): void {
  const next = { ...mocks.mockInstalledSkillContents };
  delete next[buildMockInstalledSkillContentKey(target.agentId, skillName)];
  mocks.mockInstalledSkillContents = next;
}

function buildMockInstalledSkillAssignment({
  agentId,
  runtimeName,
  templateName,
  version,
  source,
  installMode,
  managedByExtensions = [],
}: {
  agentId: string;
  runtimeName: string;
  templateName: string;
  version: string;
  source: "builtin" | "project-local";
  installMode: "catalog" | "override";
  managedByExtensions?: string[];
}): InstalledSkillAssignmentInfo {
  return {
    name: runtimeName,
    template_name: templateName,
    version,
    source,
    local_path: buildMockLocalSkillPath(agentId, runtimeName),
    local_state: "clean",
    install_mode: installMode,
    managed_by_extensions: managedByExtensions,
  };
}

function replaceMockTargetAssignments(
  mocks: E2eMocks,
  target: MockSkillTarget,
  nextAssignments: InstalledSkillAssignmentInfo[],
): void {
  if (target.role === "keeper") {
    mocks.mockProjectDetail = {
      ...mocks.mockProjectDetail,
      keeper_installed_skills: nextAssignments.map((item) => item.name),
      keeper_skill_assignments: nextAssignments,
    };
    return;
  }

  mocks.mockProjectDetail = {
    ...mocks.mockProjectDetail,
    scouts: mocks.mockProjectDetail.scouts.map((scout, index) => (
      index === target.scoutIndex
        ? {
            ...scout,
            installed_skills: nextAssignments.map((item) => item.name),
            installed_skill_assignments: nextAssignments,
          }
        : scout
    )),
  };
}

function getMockKeeperExtensionAssignments(projectDetail: ProjectDetail): ProjectExtensionAssignment[] {
  return cloneMock(projectDetail.keeper_extension_assignments ?? []);
}

function getMockScoutExtensionAssignments(projectDetail: ProjectDetail, index: number): ProjectExtensionAssignment[] {
  const scout = projectDetail.scouts[index];
  if (!scout) {
    return [];
  }
  return cloneMock(scout.extension_assignments ?? []);
}

function mergeMockSkillAssignments(
  current: InstalledSkillAssignmentInfo[],
  additions: InstalledSkillAssignmentInfo[],
): InstalledSkillAssignmentInfo[] {
  const nextByName = new Map(current.map((item) => [item.name, item]));
  for (const addition of additions) {
    nextByName.set(addition.name, addition);
  }
  return Array.from(nextByName.values()).sort((left, right) => left.name.localeCompare(right.name));
}

function removeMockSkillAssignments(
  current: InstalledSkillAssignmentInfo[],
  namesToRemove: readonly string[],
): InstalledSkillAssignmentInfo[] {
  const blocked = new Set(namesToRemove);
  return current.filter((item) => !blocked.has(item.name));
}

function upsertMockExtensionAssignment(
  current: ProjectExtensionAssignment[],
  assignment: ProjectExtensionAssignment,
): ProjectExtensionAssignment[] {
  const nextByExtension = new Map(current.map((item) => [item.extension_id, item]));
  nextByExtension.set(assignment.extension_id, assignment);
  return Array.from(nextByExtension.values()).sort((left, right) => left.extension_id.localeCompare(right.extension_id));
}

function removeMockExtensionAssignment(
  current: ProjectExtensionAssignment[],
  extensionId: string,
): ProjectExtensionAssignment[] {
  return current.filter((item) => item.extension_id !== extensionId);
}

function buildStarterSkillAssignments(
  extensionId: string,
  version: string,
  agentId: string,
): InstalledSkillAssignmentInfo[] {
  return (STARTER_EXTENSION_SKILL_NAMES[extensionId] ?? []).map((name) => buildMockInstalledSkillAssignment({
    agentId,
    runtimeName: name,
    templateName: name,
    version,
    source: "builtin",
    installMode: "catalog",
    managedByExtensions: [extensionId],
  }));
}

function buildMockExtensionAssignment(
  mocks: E2eMocks,
  request: AssignExtensionRequest | UnassignExtensionRequest,
  version: string,
): ProjectExtensionAssignment {
  return {
    project_id: request.project_id,
    extension_id: request.extension_id,
    version,
    assignment_type: request.assignment_type,
    agent_id: request.assignment_type === "agent" ? (request.agent_id ?? null) : null,
    enabled: true,
    assigned_at: "2025-06-01T08:30:00Z",
    assigned_by: mocks.mockUser.username,
  };
}

function applyMockStarterExtensionAssignment(
  mocks: E2eMocks,
  request: AssignExtensionRequest,
): void {
  if (request.project_id !== mocks.mockProjectDetail.project_id) {
    throw new ApiError(404, `Project '${request.project_id}' not found.`);
  }

  if (request.assignment_type === "project") {
    const starterAssignments = buildStarterSkillAssignments(
      request.extension_id,
      request.version.trim() || "0.9.0",
      getMockKeeperAgentId(mocks.mockProjectDetail),
    );
    if (starterAssignments.length === 0) {
      return;
    }
    const nextAssignments = mergeMockSkillAssignments(
      getMockKeeperAssignments(mocks.mockProjectDetail),
      starterAssignments,
    );
    const nextExtensionAssignments = upsertMockExtensionAssignment(
      getMockKeeperExtensionAssignments(mocks.mockProjectDetail),
      buildMockExtensionAssignment(mocks, request, request.version.trim() || "0.9.0"),
    );
    mocks.mockProjectDetail = {
      ...mocks.mockProjectDetail,
      keeper_installed_skills: nextAssignments.map((item) => item.name),
      keeper_skill_assignments: nextAssignments,
      keeper_extension_assignments: nextExtensionAssignments,
    };
    return;
  }

  const scoutIndex = mocks.mockProjectDetail.scouts.findIndex((candidate) => candidate.agent_id === request.agent_id);
  if (scoutIndex === -1) {
    throw new ApiError(404, `Scout '${request.agent_id}' not found.`);
  }
  const starterAssignments = buildStarterSkillAssignments(
    request.extension_id,
    request.version.trim() || "0.9.0",
    request.agent_id ?? "",
  );
  if (starterAssignments.length === 0) {
    return;
  }
  const nextAssignments = mergeMockSkillAssignments(
    getMockScoutAssignments(mocks.mockProjectDetail, scoutIndex),
    starterAssignments,
  );
  const nextExtensionAssignments = upsertMockExtensionAssignment(
    getMockScoutExtensionAssignments(mocks.mockProjectDetail, scoutIndex),
    buildMockExtensionAssignment(mocks, request, request.version.trim() || "0.9.0"),
  );
  mocks.mockProjectDetail = {
    ...mocks.mockProjectDetail,
    scouts: mocks.mockProjectDetail.scouts.map((scout, index) => (
      index === scoutIndex
        ? {
            ...scout,
            installed_skills: nextAssignments.map((item) => item.name),
            installed_skill_assignments: nextAssignments,
            extension_assignments: nextExtensionAssignments,
          }
        : scout
    )),
  };
}

function revokeMockStarterExtensionSkills(
  mocks: E2eMocks,
  extensionId: string,
): void {
  const starterSkillNames = STARTER_EXTENSION_SKILL_NAMES[extensionId] ?? [];
  if (starterSkillNames.length === 0) {
    return;
  }

  const nextKeeperAssignments = removeMockSkillAssignments(
    getMockKeeperAssignments(mocks.mockProjectDetail),
    starterSkillNames,
  );
  const nextKeeperExtensionAssignments = removeMockExtensionAssignment(
    getMockKeeperExtensionAssignments(mocks.mockProjectDetail),
    extensionId,
  );
  mocks.mockProjectDetail = {
    ...mocks.mockProjectDetail,
    keeper_installed_skills: nextKeeperAssignments.map((item) => item.name),
    keeper_skill_assignments: nextKeeperAssignments,
    keeper_extension_assignments: nextKeeperExtensionAssignments,
    scouts: mocks.mockProjectDetail.scouts.map((scout, index) => {
      const nextScoutAssignments = removeMockSkillAssignments(
        getMockScoutAssignments(mocks.mockProjectDetail, index),
        starterSkillNames,
      );
      const nextScoutExtensionAssignments = removeMockExtensionAssignment(
        getMockScoutExtensionAssignments(mocks.mockProjectDetail, index),
        extensionId,
      );
      return {
        ...scout,
        installed_skills: nextScoutAssignments.map((item) => item.name),
        installed_skill_assignments: nextScoutAssignments,
        extension_assignments: nextScoutExtensionAssignments,
      };
    }),
  };
}

function unassignMockStarterExtension(
  mocks: E2eMocks,
  request: UnassignExtensionRequest,
): void {
  const starterSkillNames = STARTER_EXTENSION_SKILL_NAMES[request.extension_id] ?? [];
  if (starterSkillNames.length === 0) {
    return;
  }
  if (request.project_id !== mocks.mockProjectDetail.project_id) {
    throw new ApiError(404, `Project '${request.project_id}' not found.`);
  }

  if (request.assignment_type === "project") {
    const nextAssignments = removeMockSkillAssignments(
      getMockKeeperAssignments(mocks.mockProjectDetail),
      starterSkillNames,
    );
    const nextExtensionAssignments = removeMockExtensionAssignment(
      getMockKeeperExtensionAssignments(mocks.mockProjectDetail),
      request.extension_id,
    );
    mocks.mockProjectDetail = {
      ...mocks.mockProjectDetail,
      keeper_installed_skills: nextAssignments.map((item) => item.name),
      keeper_skill_assignments: nextAssignments,
      keeper_extension_assignments: nextExtensionAssignments,
    };
    return;
  }

  const scoutIndex = mocks.mockProjectDetail.scouts.findIndex((candidate) => candidate.agent_id === request.agent_id);
  if (scoutIndex === -1) {
    throw new ApiError(404, `Scout '${request.agent_id}' not found.`);
  }
  const nextAssignments = removeMockSkillAssignments(
    getMockScoutAssignments(mocks.mockProjectDetail, scoutIndex),
    starterSkillNames,
  );
  const nextExtensionAssignments = removeMockExtensionAssignment(
    getMockScoutExtensionAssignments(mocks.mockProjectDetail, scoutIndex),
    request.extension_id,
  );
  mocks.mockProjectDetail = {
    ...mocks.mockProjectDetail,
    scouts: mocks.mockProjectDetail.scouts.map((scout, index) => (
      index === scoutIndex
        ? {
            ...scout,
            installed_skills: nextAssignments.map((item) => item.name),
            installed_skill_assignments: nextAssignments,
            extension_assignments: nextExtensionAssignments,
          }
        : scout
    )),
  };
}

function updateMockExtensionAssignmentVersion(
  mocks: E2eMocks,
  request: UpdateExtensionAssignmentVersionRequest,
): UpdateExtensionAssignmentVersionResponse {
  if (request.project_id !== mocks.mockProjectDetail.project_id) {
    throw new ApiError(404, `Project '${request.project_id}' not found.`);
  }

  const installedVersion = mocks.mockInstalledExtensions.find(
    (item) => item.extension_id === request.extension_id,
  )?.version ?? request.target_version.trim();

  const target = resolveMockSkillTarget(mocks.mockProjectDetail, {
    target_agent_id: request.assignment_type === "agent" ? request.agent_id ?? null : null,
  });
  if (!target) {
    throw new ApiError(404, "Target agent not found.");
  }
  const extensionAssignments = target.role === "keeper"
    ? getMockKeeperExtensionAssignments(mocks.mockProjectDetail)
    : getMockScoutExtensionAssignments(mocks.mockProjectDetail, target.scoutIndex ?? 0);
  const currentAssignment = extensionAssignments.find((item) => item.extension_id === request.extension_id);
  if (!currentAssignment) {
    throw new ApiError(404, `Extension '${request.extension_id}' is not assigned to the selected target.`);
  }

  const currentSkillAssignments = target.role === "keeper"
    ? getMockKeeperAssignments(mocks.mockProjectDetail)
    : getMockScoutAssignments(mocks.mockProjectDetail, target.scoutIndex ?? 0);
  const affectedLocalCopies = currentSkillAssignments.filter((item) => (
    (item.managed_by_extensions ?? []).includes(request.extension_id)
  ));
  if (
    request.target_version.trim() !== currentAssignment.version
    && request.conflict_action == null
    && affectedLocalCopies.some((item) => item.local_state === "dirty")
  ) {
    return {
      project_id: request.project_id,
      extension_id: request.extension_id,
      assignment_type: request.assignment_type,
      agent_id: request.agent_id ?? null,
      target_agent_id: target.agentId,
      target_agent_role: target.role,
      group_id: target.role === "scout" ? target.groupId : null,
      previous_version: currentAssignment.version,
      version: currentAssignment.version,
      installed_version: installedVersion,
      status: "conflict",
      message: `Extension '${request.extension_id}' has dirty project-local copies on target ${target.agentId}. Review or confirm the version update before continuing.`,
      affected_local_copies: affectedLocalCopies,
      supported_conflict_actions: ["cancel", "overwrite"],
    };
  }

  if (request.target_version.trim() === currentAssignment.version) {
    return {
      project_id: request.project_id,
      extension_id: request.extension_id,
      assignment_type: request.assignment_type,
      agent_id: request.agent_id ?? null,
      target_agent_id: target.agentId,
      target_agent_role: target.role,
      group_id: target.role === "scout" ? target.groupId : null,
      previous_version: currentAssignment.version,
      version: currentAssignment.version,
      installed_version: installedVersion,
      status: "already_at_version",
      message: `Extension '${request.extension_id}' is already pinned to version '${currentAssignment.version}' for target ${target.agentId}.`,
      affected_local_copies: affectedLocalCopies,
      supported_conflict_actions: [],
    };
  }

  const nextExtensionAssignment: ProjectExtensionAssignment = {
    ...currentAssignment,
    version: request.target_version.trim(),
    assigned_by: mocks.mockUser.username,
    assigned_at: "2025-06-01T08:30:00Z",
  };
  const nextExtensionAssignments = upsertMockExtensionAssignment(extensionAssignments, nextExtensionAssignment);
  const nextSkillAssignments = currentSkillAssignments.map((item) => (
    (item.managed_by_extensions ?? []).includes(request.extension_id)
      ? { ...item, version: request.target_version.trim() }
      : item
  ));
  replaceMockTargetAssignments(mocks, target, nextSkillAssignments);
  if (target.role === "keeper") {
    mocks.mockProjectDetail = {
      ...mocks.mockProjectDetail,
      keeper_extension_assignments: nextExtensionAssignments,
    };
  } else {
    mocks.mockProjectDetail = {
      ...mocks.mockProjectDetail,
      scouts: mocks.mockProjectDetail.scouts.map((scout, index) => (
        index === target.scoutIndex
          ? {
              ...scout,
              extension_assignments: nextExtensionAssignments,
            }
          : scout
      )),
    };
  }

  return {
    project_id: request.project_id,
    extension_id: request.extension_id,
    assignment_type: request.assignment_type,
    agent_id: request.agent_id ?? null,
    target_agent_id: target.agentId,
    target_agent_role: target.role,
    group_id: target.role === "scout" ? target.groupId : null,
    previous_version: currentAssignment.version,
    version: request.target_version.trim(),
    installed_version: installedVersion,
    status: "updated",
    message: `Extension '${request.extension_id}' now uses version '${request.target_version.trim()}' for target ${target.agentId}.`,
    affected_local_copies: nextSkillAssignments.filter((item) => (
      (item.managed_by_extensions ?? []).includes(request.extension_id)
    )),
    supported_conflict_actions: [],
  };
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const e2eMocks = getE2eMocks();
  if (e2eMocks) {
    return resolveE2eMock<T>(endpoint, options, e2eMocks);
  }

  const url = `${API_BASE_URL}${endpoint}`;
  const response = await fetch(url, {
    ...options,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });

  if (!response.ok) {
    let detail: unknown = undefined;
    let message = response.statusText || "Request failed";
    try {
      const contentType = response.headers.get("content-type") ?? "";
      if (contentType.includes("application/json")) {
        const body = await response.json();
        if (body && typeof body === "object" && "detail" in body) {
          detail = (body as { detail?: unknown }).detail;
        } else {
          detail = body;
        }
        if (typeof detail === "string" && detail) {
          message = detail;
        } else if (
          detail
          && typeof detail === "object"
          && "message" in detail
          && typeof (detail as { message?: unknown }).message === "string"
        ) {
          message = (detail as { message: string }).message;
        } else {
          message = JSON.stringify(body);
        }
      } else {
        const text = await response.text();
        if (text) {
          message = text;
          detail = text;
        }
      }
    } catch {
      const text = await response.text().catch(() => response.statusText);
      if (text) {
        message = text;
        detail = text;
      }
    }
    throw new ApiError(response.status, message, detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentLength = response.headers.get("content-length");
  if (contentLength === "0") {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    const text = await response.text();
    return (text === "" ? undefined : text) as T;
  }

  return response.json() as Promise<T>;
}

const apiClient = createApiClient(request);

async function resolveE2eMock<T>(
  endpoint: string,
  options: RequestInit | undefined,
  mocks: E2eMocks,
): Promise<T> {
  const url = new URL(endpoint, window.location.origin);
  const path = url.pathname !== "/" && url.pathname.endsWith("/") ? url.pathname.slice(0, -1) : url.pathname;
  const method = (options?.method ?? "GET").toUpperCase();

  const reject = (status: number, detail: string): never => {
    throw new ApiError(status, detail);
  };

  if (path === "/healthz") {
    return { status: "ok", db: "healthy", agents: { active: 2 } } as T;
  }

  if (path === "/api/auth/me") {
    if (!mocks.authenticated) {
      return reject(401, "Not authenticated");
    }
    return mocks.mockUser as T;
  }

  if (path === "/api/auth/login") {
    const body = options?.body && typeof options.body === "string" ? JSON.parse(options.body) : {};
    if (body?.username === "admin" && body?.password === "password") {
      setE2eAuthenticated(true);
      return { message: "ok" } as T;
    }
    return reject(401, "Invalid username or password");
  }

  if (path === "/api/auth/logout") {
    setE2eAuthenticated(false);
    return { message: "ok" } as T;
  }

  if (path === "/api/auth/activate" && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as { token?: string; username?: string }
      : {};
    if (body.token === "expired-token" || body.token === "invalid-token") {
      return reject(410, "Activation link is invalid or has expired");
    }
    return {
      message: "Account activated successfully",
      username: body.username ?? "new-user",
    } as T;
  }

  if (path === "/api/auth/activate/status" && method === "GET") {
    const token = new URLSearchParams(url.search).get("token");
    if (token === "expired-token" || token === "invalid-token") {
      return {
        status: "invalid_or_expired",
        message: "Activation link is invalid or has expired.",
        username: null,
      } as T;
    }
    if (token === "used-token") {
      return {
        status: "already_activated",
        message: "This activation link has already been used.",
        username: "existing-user",
      } as T;
    }
    return {
      status: "pending_activation",
      message: "Activation link is valid.",
      username: "new-user",
    } as T;
  }

  if (path === "/api/auth/activate/bind-existing" && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as { token?: string; username?: string }
      : {};
    if (body.token === "expired-token" || body.token === "invalid-token") {
      return reject(410, "Activation link is invalid or has expired");
    }
    if (body.username === "wrong-user") {
      return reject(401, "Invalid username or password");
    }
    return {
      message: "Existing account bound successfully",
      username: body.username ?? "existing-user",
    } as T;
  }

  if (path === "/api/projects/account-token-usage" && method === "GET") {
    return cloneMock(mocks.mockTokenUsage) as T;
  }

  if (path === "/api/projects/account-token-usage/projects" && method === "GET") {
    return cloneMock(mocks.mockAgentTokenUsage) as T;
  }

  if (path === "/api/projects") {
    if (method === "GET") {
      const requestedStatuses = url.searchParams.getAll("status");
      const visibleStatuses = new Set(
        requestedStatuses.length > 0 ? requestedStatuses : ["active"],
      );
      return cloneMock(
        mocks.mockProjects.filter((project) => visibleStatuses.has(project.status)),
      ) as T;
    }
    return mocks.mockProjects[0] as T;
  }

  if (path === `/api/projects/${mocks.mockProjectDetail.project_id}`) {
    return mocks.mockProjectDetail as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/ai-settings$/)) {
    if (method === "GET") {
      return cloneMock(mocks.mockProjectAiSettings) as T;
    }

    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as ProjectAISettings
      : mocks.mockProjectAiSettings.settings;
    mocks.mockProjectAiSettings = {
      ...mocks.mockProjectAiSettings,
      settings: {
        ...mocks.mockProjectAiSettings.settings,
        ...body,
      },
    };
    return cloneMock(mocks.mockProjectAiSettings) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/skill-policy$/)) {
    if (method === "GET") {
      return cloneMock(mocks.mockProjectSkillPolicy) as T;
    }

    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as ProjectSkillPolicyUpdateRequest
      : mocks.mockProjectSkillPolicy;
    mocks.mockProjectSkillPolicy = {
      install_grants: {
        pm: {
          keeper: {
            ...body.install_grants.pm.keeper,
            allowed_skills: normalizeMockAllowedSkills(body.install_grants.pm.keeper.allowed_skills),
          },
          scout: {
            ...body.install_grants.pm.scout,
            allowed_skills: normalizeMockAllowedSkills(body.install_grants.pm.scout.allowed_skills),
          },
        },
        admin: {
          keeper: {
            ...body.install_grants.admin.keeper,
            allowed_skills: normalizeMockAllowedSkills(body.install_grants.admin.keeper.allowed_skills),
          },
          scout: {
            ...body.install_grants.admin.scout,
            allowed_skills: normalizeMockAllowedSkills(body.install_grants.admin.scout.allowed_skills),
          },
        },
        system: {
          keeper: {
            ...body.install_grants.system.keeper,
            allowed_skills: normalizeMockAllowedSkills(body.install_grants.system.keeper.allowed_skills),
          },
          scout: {
            ...body.install_grants.system.scout,
            allowed_skills: normalizeMockAllowedSkills(body.install_grants.system.scout.allowed_skills),
          },
        },
      },
    };
    return cloneMock(mocks.mockProjectSkillPolicy) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/operational-action-settings$/)) {
    if (method === "GET") {
      return cloneMock(mocks.mockProjectOperationalActionSettings) as T;
    }

    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as ProjectOperationalActionSettingsUpdateRequest
      : {
          enabled_pack_ids: mocks.mockProjectOperationalActionSettings.packs
            ?.filter((pack) => pack.enabled)
            .map((pack) => pack.pack_id) ?? [],
          approval_required: true,
          required_role: mocks.mockProjectOperationalActionSettings.policy?.required_role ?? "pm",
        };
    const enabled = new Set(body.enabled_pack_ids ?? []);
    const connectorMode = body.connector_mode
      ?? mocks.mockProjectOperationalActionSettings.policy?.connector_mode
      ?? "local_record_only";
    const externalWritebackEnabled = connectorMode === "target_binding"
      && (body.external_writeback_enabled
        ?? mocks.mockProjectOperationalActionSettings.policy?.external_writeback_enabled
        ?? false);
    mocks.mockProjectOperationalActionSettings = {
      ...mocks.mockProjectOperationalActionSettings,
      packs: (mocks.mockProjectOperationalActionSettings.packs ?? []).map((pack) => ({
        ...pack,
        enabled: enabled.has(pack.pack_id),
      })),
      policy: {
        approval_required: body.approval_required ?? true,
        required_role: body.required_role ?? "pm",
        connector_mode: connectorMode,
        external_writeback_enabled: externalWritebackEnabled,
      },
    };
    return cloneMock(mocks.mockProjectOperationalActionSettings) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/skills\/catalog$/) && method === "GET") {
    const actorRole = (mocks.mockUser.role ?? "pm") as "pm" | "admin" | "system";
    const targetRole = (url.searchParams.get("target_agent_role") ?? "scout") as "keeper" | "scout";
    return buildMockSkillCatalog(mocks.mockProjectSkillPolicy, {
      actorRole,
      targetRole,
    }) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/skills\/install$/) && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as ProjectSkillInstallRequest
      : null;
    if (!body) {
      return reject(400, "Missing install payload");
    }

    const target = resolveMockSkillTarget(mocks.mockProjectDetail, body);
    if (!target) {
      return reject(404, "Target agent not found");
    }
    const targetRole = target.role;
    const isAdminOverride = mocks.mockUser.role === "admin" && body.install_mode === "override";
    const catalog = buildMockSkillCatalog(mocks.mockProjectSkillPolicy, {
      actorRole: mocks.mockUser.role,
      targetRole,
    });
    const selectedFromCatalog = (catalog.items ?? []).find((item) => item.skill_name === body.skill_name);
    const selected = selectedFromCatalog ?? (isAdminOverride
      ? {
          skill_name: body.skill_name,
          version: body.version?.trim() || "1.0.0",
          source: body.source ?? "builtin",
          description: "Installed through admin override mode.",
          compatible_agent_roles: [targetRole],
        } satisfies ProjectSkillCatalogItem
      : null);
    if (!selected) {
      return reject(400, `Skill '${body.skill_name}' is not installable for ${targetRole}.`);
    }

    const runtimeName = body.runtime_name?.trim() || selected.skill_name;
    const currentAssignments = target.role === "keeper"
      ? getMockKeeperAssignments(mocks.mockProjectDetail)
      : getMockScoutAssignments(mocks.mockProjectDetail, target.scoutIndex ?? 0);
    const current = currentAssignments.find((item) => item.name === runtimeName);
    if (current && body.conflict_action !== "overwrite") {
      return {
        target_agent_id: target.agentId,
        target_agent_role: target.role,
        group_id: target.groupId,
        skill_name: runtimeName,
        template_name: current.template_name ?? body.skill_name,
        version: current.version ?? selected.version,
        source: current.source ?? selected.source,
        local_path: current.local_path ?? null,
        local_state: current.local_state ?? null,
        status: "conflict",
        supported_conflict_actions: ["cancel", "overwrite", "rename"],
        message: `Skill '${runtimeName}' already exists on target agent ${target.agentId}. Choose overwrite or rename to continue.`,
      } satisfies ProjectSkillInstallResponse as T;
    }

    const nextAssignment = buildMockInstalledSkillAssignment({
      agentId: target.agentId,
      runtimeName,
      templateName: selected.skill_name,
      version: selected.version,
      source: selected.source,
      installMode: body.install_mode ?? "catalog",
    });
    replaceMockTargetAssignments(
      mocks,
      target,
      mergeMockSkillAssignments(currentAssignments, [nextAssignment]),
    );
    setMockInstalledSkillContent(mocks, target, nextAssignment, {
      skill_markdown: buildMockInstalledSkillMarkdown(selected.skill_name, selected.version),
      script_content: buildMockInstalledSkillScript(runtimeName),
    });

    const status = current ? "already_installed" : "installed";
    return {
      target_agent_id: target.agentId,
      target_agent_role: target.role,
      group_id: target.groupId,
      skill_name: runtimeName,
      template_name: selected.skill_name,
      version: selected.version,
      source: selected.source,
      local_path: nextAssignment.local_path ?? null,
      local_state: nextAssignment.local_state ?? null,
      status,
      message:
        status === "installed"
          ? `Skill '${runtimeName}' installed on target agent ${target.agentId}.`
          : `Skill '${runtimeName}' overwritten on target agent ${target.agentId}.`,
    } satisfies ProjectSkillInstallResponse as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/skills\/upgrade$/) && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as ProjectSkillUpgradeRequest
      : null;
    if (!body) {
      return reject(400, "Missing upgrade payload");
    }

    if (!body.target_version.trim()) {
      return reject(400, "target_version is required");
    }

    const target = resolveMockSkillTarget(mocks.mockProjectDetail, body);
    if (!target) {
      return reject(404, "Target agent not found");
    }
    const currentAssignments = target.role === "keeper"
      ? getMockKeeperAssignments(mocks.mockProjectDetail)
      : getMockScoutAssignments(mocks.mockProjectDetail, target.scoutIndex ?? 0);
    const current = currentAssignments.find((item) => item.name === body.skill_name);
    if (!current) {
      return reject(400, `Skill '${body.skill_name}' is not installed on target agent ${target.agentId}.`);
    }
    const currentVersion = current.version ?? "1.0.0";
    const currentSource = current.source ?? "builtin";
    if (current.local_state === "dirty" && body.conflict_action !== "overwrite") {
      return {
        target_agent_id: target.agentId,
        target_agent_role: target.role,
        group_id: target.groupId,
        skill_name: body.skill_name,
        template_name: current.template_name ?? current.name,
        previous_version: currentVersion,
        version: currentVersion,
        source: currentSource,
        local_path: current.local_path ?? null,
        local_state: current.local_state,
        status: "conflict",
        supported_conflict_actions: ["cancel", "overwrite", "rename"],
        message: `Skill '${body.skill_name}' has local modifications on target agent ${target.agentId}. Choose overwrite or rename to continue.`,
      } satisfies ProjectSkillUpgradeResponse as T;
    }
    const status = currentVersion === body.target_version.trim() ? "already_at_version" : "upgraded";
    const nextAssignments = currentAssignments.map((item) => (
      item.name === body.skill_name
        ? {
            ...item,
            template_name: item.template_name ?? item.name,
            version: body.target_version.trim(),
            local_path: item.local_path ?? buildMockLocalSkillPath(target.agentId, item.name),
            local_state: "clean" as const,
            install_mode: item.install_mode ?? body.install_mode ?? "catalog",
          }
        : item
    ));
    replaceMockTargetAssignments(mocks, target, nextAssignments);
    const nextAssignment = nextAssignments.find((item) => item.name === body.skill_name) ?? current;
    setMockInstalledSkillContent(
      mocks,
      target,
      nextAssignment,
      {
        skill_markdown: buildMockInstalledSkillMarkdown(
          nextAssignment.template_name ?? nextAssignment.name,
          body.target_version.trim(),
        ),
        script_content: getMockInstalledSkillContent(mocks, target, current).script_content,
      },
    );
    return {
      target_agent_id: target.agentId,
      target_agent_role: target.role,
      group_id: target.groupId,
      skill_name: body.skill_name,
      template_name: current.template_name ?? current.name,
      previous_version: currentVersion,
      version: body.target_version.trim(),
      source: currentSource,
      local_path: current.local_path ?? buildMockLocalSkillPath(target.agentId, body.skill_name),
      local_state: "clean",
      status,
      message: `Skill '${body.skill_name}' upgraded to version ${body.target_version.trim()} on target agent ${target.agentId}.`,
    } satisfies ProjectSkillUpgradeResponse as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/skills\/remove$/) && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as ProjectSkillRemoveRequest
      : null;
    if (!body) {
      return reject(400, "Missing remove payload");
    }

    const target = resolveMockSkillTarget(mocks.mockProjectDetail, body);
    if (!target) {
      return reject(404, "Target agent not found");
    }
    const currentAssignments = target.role === "keeper"
      ? getMockKeeperAssignments(mocks.mockProjectDetail)
      : getMockScoutAssignments(mocks.mockProjectDetail, target.scoutIndex ?? 0);
    const current = currentAssignments.find((item) => item.name === body.skill_name);
    if (!current) {
      return {
        target_agent_id: target.agentId,
        target_agent_role: target.role,
        group_id: target.groupId,
        skill_name: body.skill_name,
        template_name: null,
        version: null,
        source: null,
        status: "not_installed",
        message: `Skill '${body.skill_name}' is not installed on target agent ${target.agentId}.`,
      } satisfies ProjectSkillRemoveResponse as T;
    }
    replaceMockTargetAssignments(
      mocks,
      target,
      currentAssignments.filter((item) => item.name !== body.skill_name),
    );
    removeMockInstalledSkillContent(mocks, target, body.skill_name);
    return {
      target_agent_id: target.agentId,
      target_agent_role: target.role,
      group_id: target.groupId,
      skill_name: body.skill_name,
      template_name: current.template_name ?? null,
      version: current.version ?? "1.0.0",
      source: current.source ?? "builtin",
      status: "removed",
      message: `Skill '${body.skill_name}' removed from target agent ${target.agentId}.`,
    } satisfies ProjectSkillRemoveResponse as T;
  }

  const installedSkillContentMatch = path.match(/^\/api\/projects\/[^/]+\/skills\/installed\/([^/]+)\/content$/);
  if (installedSkillContentMatch && method === "GET") {
    const skillName = decodeURIComponent(installedSkillContentMatch[1] ?? "");
    const targetAgentId = url.searchParams.get("target_agent_id") ?? "";
    const target = resolveMockSkillTarget(mocks.mockProjectDetail, { target_agent_id: targetAgentId });
    if (!target) {
      return reject(404, "Target agent not found");
    }
    const currentAssignments = target.role === "keeper"
      ? getMockKeeperAssignments(mocks.mockProjectDetail)
      : getMockScoutAssignments(mocks.mockProjectDetail, target.scoutIndex ?? 0);
    const current = currentAssignments.find((item) => item.name === skillName);
    if (!current) {
      return reject(404, `Skill '${skillName}' is not installed on target agent ${target.agentId}.`);
    }
    if (!current.local_path) {
      return reject(409, `Installed skill '${skillName}' on target agent ${target.agentId} does not have a materialized local copy.`);
    }
    if (current.local_state === "missing") {
      return reject(409, `Installed skill '${skillName}' on target agent ${target.agentId} is missing its materialized local copy. Reinstall it before editing.`);
    }
    return getMockInstalledSkillContent(mocks, target, current) as T;
  }

  if (installedSkillContentMatch && method === "PUT") {
    const skillName = decodeURIComponent(installedSkillContentMatch[1] ?? "");
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as ProjectInstalledSkillContentUpdateRequest
      : null;
    if (!body) {
      return reject(400, "Missing installed skill content payload");
    }
    const target = resolveMockSkillTarget(mocks.mockProjectDetail, { target_agent_id: body.target_agent_id });
    if (!target) {
      return reject(404, "Target agent not found");
    }
    const currentAssignments = target.role === "keeper"
      ? getMockKeeperAssignments(mocks.mockProjectDetail)
      : getMockScoutAssignments(mocks.mockProjectDetail, target.scoutIndex ?? 0);
    const current = currentAssignments.find((item) => item.name === skillName);
    if (!current) {
      return reject(404, `Skill '${skillName}' is not installed on target agent ${target.agentId}.`);
    }
    if (!current.local_path) {
      return reject(409, `Installed skill '${skillName}' on target agent ${target.agentId} does not have a materialized local copy.`);
    }
    const nextAssignments = currentAssignments.map((item) => (
      item.name === skillName
        ? {
            ...item,
            local_state: "dirty" as const,
          }
        : item
    ));
    replaceMockTargetAssignments(mocks, target, nextAssignments);
    const nextAssignment = nextAssignments.find((item) => item.name === skillName) ?? current;
    setMockInstalledSkillContent(mocks, target, nextAssignment, {
      skill_markdown: body.skill_markdown,
      script_content: body.script_content,
    });
    return {
      ...getMockInstalledSkillContent(mocks, target, nextAssignment),
      local_state: "dirty",
    } satisfies ProjectInstalledSkillContentInfo as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/agents\/ai-settings\/effective-summary$/) && method === "GET") {
    const projectId = path.split("/")[3] ?? "";
    const items = mocks.mockEffectiveAgentAiSettings.filter((candidate) => candidate.project_id === projectId);
    const keeper = items.find((candidate) => candidate.role === "keeper") ?? null;
    const scouts = items.filter((candidate) => candidate.role === "scout");
    const grouped = new Map<string, {
      item: EffectiveAgentAISettings;
      count: number;
    }>();
    for (const item of scouts) {
      const key = JSON.stringify({
        role: item.role,
        effective_profile: item.effective_profile,
        effective_source: item.effective_source,
        llm_config: item.llm_config,
      });
      const current = grouped.get(key);
      grouped.set(key, { item, count: current ? current.count + 1 : 1 });
    }
    const exceptionSources = new Set(["agent_override", "group_scout_override", "task_explicit_model"]);
    return cloneMock({
      project_id: projectId,
      keeper,
      scout_total: scouts.length,
      scout_groups: Array.from(grouped.values()).map(({ item, count }) => ({
        role: item.role,
        effective_profile: item.effective_profile,
        effective_source: item.effective_source,
        llm_config: item.llm_config,
        source_chain: item.source_chain ?? [],
        count,
      })),
      scout_exceptions: scouts.filter((item) => exceptionSources.has(item.effective_source)),
    } satisfies ProjectEffectiveAISettingsSummary) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/agents\/[^/]+\/ai-settings\/effective$/) && method === "GET") {
    const agentId = decodeURIComponent(path.split("/")[5] ?? "");
    const resolved = mocks.mockEffectiveAgentAiSettings.find((candidate) => candidate.agent_id === agentId);
    if (!resolved) {
      return reject(404, "Agent not found");
    }
    return cloneMock(resolved) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/sessions$/) && method === "GET") {
    const projectId = path.split("/")[3] ?? "";
    const source = url.searchParams.get("source");
    const agentId = url.searchParams.get("agent_id");
    const limit = Number(url.searchParams.get("limit") ?? "50");
    const offset = Number(url.searchParams.get("offset") ?? "0");
    const items = mocks.mockProjectSessions
      .filter((session) => session.project_id === projectId)
      .filter((session) => (source ? session.source === source : true))
      .filter((session) => (agentId ? session.agent_id === agentId : true))
      .sort((left, right) => Date.parse(right.last_message_at) - Date.parse(left.last_message_at))
      .slice(offset, offset + limit)
      .map(buildSessionListItem);
    return cloneMock(items) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/sessions\/[^/]+$/) && method === "GET") {
    const [, , , projectId, , sessionId] = path.split("/");
    const session = mocks.mockProjectSessions.find(
      (candidate) => candidate.project_id === projectId && candidate.session_id === sessionId,
    );
    if (!session) {
      return reject(404, "Session not found");
    }
    return cloneMock(session) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/sessions\/[^/]+\/messages$/) && method === "POST") {
    const [, , , projectId, , sessionId] = path.split("/");
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as PostSessionMessageRequest
      : { content_text: "" };
    const session = mocks.mockProjectSessions.find(
      (candidate) => candidate.project_id === projectId && candidate.session_id === sessionId,
    );
    if (!session) {
      return reject(404, "Session not found");
    }
    const turnNumber = Math.floor(session.messages.length / 2) + 1;
    const userTimestamp = nextMockTimestamp(turnNumber * 2);
    const assistantTimestamp = nextMockTimestamp(turnNumber * 2 + 1);
    const runId = `${session.agent_role}-run-${String(turnNumber).padStart(3, "0")}`;
    const traceId = `${session.agent_role}-trace-${String(turnNumber).padStart(3, "0")}`;
    session.messages.push(
      {
        message_id: `${session.session_id}-msg-${String(turnNumber).padStart(3, "0")}-user`,
        session_id: session.session_id,
        project_id: session.project_id,
        agent_id: session.agent_id,
        run_id: runId,
        trace_id: traceId,
        role: "user",
        sender_id: session.counterparty_id,
        sender_name: session.counterparty_name ?? "Dashboard User",
        content_text: body.content_text,
        content_json: {},
        message_source_id: null,
        created_at: userTimestamp,
      },
      {
        message_id: `${session.session_id}-msg-${String(turnNumber).padStart(3, "0")}-assistant`,
        session_id: session.session_id,
        project_id: session.project_id,
        agent_id: session.agent_id,
        run_id: runId,
        trace_id: traceId,
        role: "assistant",
        sender_id: null,
        sender_name: session.agent_role === "scout" ? "Scout" : "Keeper",
        content_text: `Mock reply: ${body.content_text}`,
        content_json: {},
        message_source_id: null,
        created_at: assistantTimestamp,
      },
    );
    session.message_count = session.messages.length;
    session.last_message_at = assistantTimestamp;
    session.last_trace_id = traceId;
    return cloneMock(session) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/sessions\/[^/]+\/messages$/) && method === "GET") {
    const [, , , projectId, , sessionId] = path.split("/");
    const session = mocks.mockProjectSessions.find(
      (candidate) => candidate.project_id === projectId && candidate.session_id === sessionId,
    );
    if (!session) {
      return reject(404, "Session not found");
    }

    const limit = Number(url.searchParams.get("limit") ?? "40");
    const beforeMessageId = url.searchParams.get("before_message_id");
    const orderedMessages = [...session.messages].sort(
      (left, right) =>
        Date.parse(left.created_at) - Date.parse(right.created_at) ||
        left.message_id.localeCompare(right.message_id),
    );
    let endIndex = orderedMessages.length;
    if (beforeMessageId) {
      const anchorIndex = orderedMessages.findIndex((message) => message.message_id === beforeMessageId);
      if (anchorIndex === -1) {
        return reject(404, "Message not found");
      }
      endIndex = anchorIndex;
    }
    const startIndex = Math.max(0, endIndex - limit);
    return cloneMock({
      session_id: session.session_id,
      project_id: session.project_id,
      messages: orderedMessages.slice(startIndex, endIndex),
      has_more_before: startIndex > 0,
    }) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/keeper-sessions$/) && method === "POST") {
    const projectId = path.split("/")[3] ?? "";
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as PostSessionMessageRequest
      : { content_text: "" };
    const sessionNumber = mocks.mockProjectSessions.filter(
      (session) => session.project_id === projectId && session.source === "web_direct",
    ).length + 1;
    const sessionId = `sess-web-direct-${String(sessionNumber).padStart(3, "0")}`;
    const runId = `run-keeper-local-${String(sessionNumber).padStart(3, "0")}`;
    const traceId = `trace-keeper-local-${String(sessionNumber).padStart(3, "0")}`;
    const userTimestamp = nextMockTimestamp(sessionNumber * 10);
    const assistantTimestamp = nextMockTimestamp(sessionNumber * 10 + 1);
    const session: ConversationSessionDetail = {
      session_id: sessionId,
      project_id: projectId,
      agent_id: `keeper:${projectId}`,
      agent_role: "keeper",
      source: "web_direct",
      counterparty_id: mocks.mockUser.username,
      counterparty_name: mocks.mockUser.username,
      group_id: null,
      status: "active",
      message_count: 2,
      started_at: userTimestamp,
      last_message_at: assistantTimestamp,
      last_trace_id: traceId,
      messages: [
        {
          message_id: `${sessionId}-msg-001-user`,
          session_id: sessionId,
          project_id: projectId,
          agent_id: `keeper:${projectId}`,
          run_id: runId,
          trace_id: traceId,
          role: "user",
          sender_id: mocks.mockUser.username,
          sender_name: mocks.mockUser.username,
          content_text: body.content_text,
          content_json: {},
          message_source_id: null,
          created_at: userTimestamp,
        },
        {
          message_id: `${sessionId}-msg-001-assistant`,
          session_id: sessionId,
          project_id: projectId,
          agent_id: `keeper:${projectId}`,
          run_id: runId,
          trace_id: traceId,
          role: "assistant",
          sender_id: null,
          sender_name: "Keeper",
          content_text: `Mock reply: ${body.content_text}`,
          content_json: {},
          message_source_id: null,
          created_at: assistantTimestamp,
        },
      ],
    };
    mocks.mockProjectSessions.unshift(session);
    return cloneMock(session) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/runs$/) && method === "GET") {
    const projectId = path.split("/")[3] ?? "";
    const agentId = url.searchParams.get("agent_id");
    const status = url.searchParams.get("status");
    const limit = Number(url.searchParams.get("limit") ?? "50");
    const offset = Number(url.searchParams.get("offset") ?? "0");
    const filteredRuns = mocks.mockProjectRuns
      .filter((run) => run.project_id === projectId)
      .filter((run) => (agentId ? run.agent_id === agentId : true))
      .filter((run) => (status ? run.status === status : true))
      .sort((left, right) => Date.parse(right.started_at) - Date.parse(left.started_at));
    return cloneMock({
      items: filteredRuns.slice(offset, offset + limit),
      total_count: filteredRuns.length,
    }) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/local-chat\/rooms$/) && method === "GET") {
    const projectId = path.split("/")[3] ?? "";
    const items = mocks.mockLocalChatRooms
      .filter((room) => room.project_id === projectId)
      .sort(
        (left, right) =>
          Date.parse(right.last_message_at ?? right.created_at) -
          Date.parse(left.last_message_at ?? left.created_at),
      )
      .map(buildRoomSummary);
    return cloneMock(items) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/local-chat\/rooms$/) && method === "POST") {
    const projectId = path.split("/")[3] ?? "";
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as CreateLocalChatRoomRequest
      : { room_name: "Local Room" };
    const roomNumber = mocks.mockLocalChatRooms.filter((room) => room.project_id === projectId).length + 1;
    const roomId = `room-local-${String(roomNumber).padStart(3, "0")}`;
    const sessionId = `sess-web-group-${String(roomNumber + 1).padStart(3, "0")}`;
    const createdAt = nextMockTimestamp(roomNumber * 20);
    const room: LocalChatRoomDetail = {
      room_id: roomId,
      project_id: projectId,
      room_name: body.room_name,
      scout_agent_id: `scout:${projectId}:${roomId}`,
      source: "web_group",
      transcript_session_id: sessionId,
      message_count: 0,
      last_trace_id: null,
      last_message_at: null,
      created_at: createdAt,
      messages: [],
    };
    const session: ConversationSessionDetail = {
      session_id: sessionId,
      project_id: projectId,
      agent_id: `scout:${projectId}:${roomId}`,
      agent_role: "scout",
      source: "web_group",
      counterparty_id: null,
      counterparty_name: body.room_name,
      group_id: roomId,
      status: "active",
      message_count: 0,
      started_at: createdAt,
      last_message_at: createdAt,
      last_trace_id: null,
      messages: [],
    };
    mocks.mockLocalChatRooms.unshift(room);
    mocks.mockProjectSessions.unshift(session);
    return cloneMock(room) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/local-chat\/rooms\/[^/]+$/) && method === "GET") {
    const [, , , projectId, , , roomId] = path.split("/");
    const room = mocks.mockLocalChatRooms.find(
      (candidate) => candidate.project_id === projectId && candidate.room_id === roomId,
    );
    if (!room) {
      return reject(404, "Local Chat room not found");
    }
    return cloneMock(room) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/local-chat\/rooms\/[^/]+\/messages$/) && method === "POST") {
    const [, , , projectId, , , roomId] = path.split("/");
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as PostLocalChatRoomMessageRequest
      : { sender_id: "", sender_name: "", content_text: "" };
    const room = mocks.mockLocalChatRooms.find(
      (candidate) => candidate.project_id === projectId && candidate.room_id === roomId,
    );
    if (!room) {
      return reject(404, "Local Chat room not found");
    }
    const session = mocks.mockProjectSessions.find(
      (candidate) => candidate.project_id === projectId && candidate.session_id === room.transcript_session_id,
    );
    if (!session) {
      return reject(404, "Transcript session not found");
    }
    const turnNumber = Math.floor(session.messages.length / 2) + 1;
    const userTimestamp = nextMockTimestamp(turnNumber * 30);
    const assistantTimestamp = nextMockTimestamp(turnNumber * 30 + 1);
    const runId = `run-scout-local-${String(turnNumber + 2).padStart(3, "0")}`;
    const traceId = `trace-scout-local-${String(turnNumber + 2).padStart(3, "0")}`;
    session.messages.push(
      {
        message_id: `${session.session_id}-msg-${String(turnNumber).padStart(3, "0")}-user`,
        session_id: session.session_id,
        project_id: projectId,
        agent_id: session.agent_id,
        run_id: runId,
        trace_id: traceId,
        role: "user",
        sender_id: body.sender_id,
        sender_name: body.sender_name,
        content_text: body.content_text,
        content_json: {},
        message_source_id: null,
        created_at: userTimestamp,
      },
      {
        message_id: `${session.session_id}-msg-${String(turnNumber).padStart(3, "0")}-assistant`,
        session_id: session.session_id,
        project_id: projectId,
        agent_id: session.agent_id,
        run_id: runId,
        trace_id: traceId,
        role: "assistant",
        sender_id: null,
        sender_name: "Scout",
        content_text: `Mock Scout reply for ${body.sender_name}: ${body.content_text}`,
        content_json: {},
        message_source_id: null,
        created_at: assistantTimestamp,
      },
    );
    session.message_count = session.messages.length;
    session.last_message_at = assistantTimestamp;
    session.last_trace_id = traceId;
    room.messages = [...session.messages];
    room.message_count = session.message_count;
    room.last_message_at = assistantTimestamp;
    room.last_trace_id = traceId;
    return cloneMock(room) as T;
  }

  if (path.endsWith("/metrics")) {
    return mocks.mockMetrics as T;
  }

  if (path.endsWith("/changes")) {
    const projectId = path.startsWith("/api/projects/") ? path.split("/")[3] : null;
    let scopedChanges = mocks.mockChanges;
    if (path === "/api/admin/platform/changes") {
      scopedChanges = mocks.mockChanges.filter((change) => change.project_id == null);
    } else if (projectId) {
      scopedChanges = mocks.mockChanges.filter((change) => change.project_id === projectId);
    }
    const limit = Number(url.searchParams.get("limit") ?? "50");
    const offset = Number(url.searchParams.get("offset") ?? "0");
    return cloneMock({
      items: scopedChanges.slice(offset, offset + limit),
      total_count: scopedChanges.length,
    } satisfies ChangeRecordPage) as T;
  }

  if (path.endsWith("/signals")) {
    return mocks.mockSignals as T;
  }

  if (path.endsWith("/scouts")) {
    return mocks.mockProjectDetail.scouts as T;
  }

  if (path.endsWith("/channels")) {
    return mocks.mockChannels as T;
  }

  if (path.endsWith("/prompt-tests")) {
    const projectId = path.split("/")[3] ?? "";
    return cloneMock(
      mocks.mockPromptTests.filter((test) => test.project_id === projectId),
    ) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/prompt-review\/config$/) && method === "GET") {
    return cloneMock(mocks.mockPromptReviewConfig) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/skill-evolution\/candidates$/) && method === "GET") {
    return [] as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/dev-tasks$/) && method === "GET") {
    const projectId = path.split("/")[3] ?? "";
    const status = url.searchParams.get("status");
    const items = mocks.mockDevTasks
      .filter((task) => task.project_id === projectId)
      .filter((task) => (status ? task.status === status : true))
      .sort((left, right) => Date.parse(right.created_at) - Date.parse(left.created_at));
    return cloneMock(items) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/dev-tasks\/[^/]+$/) && method === "GET") {
    const [, , , projectId, , taskId] = path.split("/");
    const task = mocks.mockDevTasks.find(
      (candidate) => candidate.project_id === projectId && candidate.id === taskId,
    );
    if (!task) {
      return reject(404, "Dev task not found");
    }
    return cloneMock(task) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/dev-tasks\/[^/]+\/artifacts$/) && method === "GET") {
    const taskId = path.split("/")[5] ?? "";
    return cloneMock(mocks.mockDevTaskArtifacts[taskId] ?? []) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/dev-tasks\/[^/]+\/artifacts\/content$/) && method === "GET") {
    const taskId = path.split("/")[5] ?? "";
    const artifactId = url.searchParams.get("artifact_id");
    const artifacts = mocks.mockDevTaskArtifacts[taskId] ?? [];
    const artifact = artifacts.find((candidate) => candidate.artifact_id === artifactId);
    if (!artifact || !artifactId) {
      return reject(404, "Artifact not found");
    }
    const content = mocks.mockDevTaskArtifactContents[artifactId];
    if (!content) {
      return reject(404, "Artifact content not found");
    }
    return cloneMock(content) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/dev-tasks\/[^/]+\/runtime-events$/) && method === "GET") {
    const taskId = path.split("/")[5] ?? "";
    return cloneMock(mocks.mockDevTaskRuntimeEvents[taskId] ?? { items: [], next_after: 0 }) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/dev-tasks\/[^/]+\/approval$/) && method === "POST") {
    const [, , , projectId, , taskId] = path.split("/");
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as DevTaskApprovalRequest
      : { approved: false, approved_by: mocks.mockUser.username };
    const task = mocks.mockDevTasks.find(
      (candidate) => candidate.project_id === projectId && candidate.id === taskId,
    );
    if (!task) {
      return reject(404, "Dev task not found");
    }
    task.status = body.approved ? "applied" : "rejected";
    task.finished_at = task.finished_at ?? new Date().toISOString();
    task.latest_event = {
      id: (task.latest_event?.id ?? 0) + 1,
      event_type: body.approved ? "applied" : "rejected",
      payload: {
        status: body.approved ? "applied" : "rejected",
        approved: body.approved,
      },
      created_at: task.finished_at,
    };
    task.result_summary = body.approved
      ? "Patch approved and applied from the dashboard."
      : "Patch rejected from the dashboard review surface.";
    return cloneMock(task) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/work-runs$/) && method === "GET") {
    const projectId = path.split("/")[3] ?? "";
    const status = url.searchParams.get("status");
    const items = mocks.mockDevTasks
      .filter((task) => task.project_id === projectId)
      .filter((task) => (status ? task.status === status : true))
      .sort((left, right) => Date.parse(right.created_at) - Date.parse(left.created_at))
      .map(workRunFromDevTask);
    return cloneMock(items) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/work-runs$/) && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as WorkRunCreateRequest
      : null;
    if (!body) {
      return reject(422, "Work Run request is required");
    }
    const now = new Date().toISOString();
    const task = devTaskFromWorkRunRequest(body, `work-run-${mocks.mockDevTasks.length + 1}`, now);
    mocks.mockDevTasks.unshift(task);
    return cloneMock(workRunFromDevTask(task)) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/work-runs\/[^/]+$/) && method === "GET") {
    const [, , , projectId, , workRunId] = path.split("/");
    const task = mocks.mockDevTasks.find(
      (candidate) => candidate.project_id === projectId && candidate.id === workRunId,
    );
    if (!task) {
      return reject(404, "Work Run not found");
    }
    return cloneMock(workRunFromDevTask(task)) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/work-runs\/[^/]+\/artifacts$/) && method === "GET") {
    const workRunId = path.split("/")[5] ?? "";
    return cloneMock((mocks.mockDevTaskArtifacts[workRunId] ?? []).map(workRunArtifactFromDevTaskArtifact)) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/work-runs\/[^/]+\/artifacts\/content$/) && method === "GET") {
    const workRunId = path.split("/")[5] ?? "";
    const artifactId = url.searchParams.get("artifact_id");
    const artifacts = mocks.mockDevTaskArtifacts[workRunId] ?? [];
    const artifact = artifacts.find((candidate) => candidate.artifact_id === artifactId);
    if (!artifact || !artifactId) {
      return reject(404, "Work Run artifact not found");
    }
    const content = mocks.mockDevTaskArtifactContents[artifactId];
    if (!content) {
      return reject(404, "Work Run artifact content not found");
    }
    return cloneMock(workRunArtifactContentFromDevTaskContent(content)) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/work-runs\/[^/]+\/runtime-events$/) && method === "GET") {
    const workRunId = path.split("/")[5] ?? "";
    return cloneMock(mocks.mockDevTaskRuntimeEvents[workRunId] ?? { items: [], next_after: 0 }) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/work-runs\/[^/]+\/cancel$/) && method === "POST") {
    const [, , , projectId, , workRunId] = path.split("/");
    const task = mocks.mockDevTasks.find(
      (candidate) => candidate.project_id === projectId && candidate.id === workRunId,
    );
    if (!task) {
      return reject(404, "Work Run not found");
    }
    if (task.status !== "queued" && task.status !== "running" && task.status !== "stale" && task.status !== "cancelled") {
      return reject(409, "Only queued, running, or stale Work Runs can be cancelled");
    }
    const now = new Date().toISOString();
    task.status = "cancelled";
    task.finished_at = task.finished_at ?? now;
    task.latest_event = {
      id: (task.latest_event?.id ?? 0) + 1,
      event_type: "cancelled",
      payload: {
        status: "cancelled",
        summary: "Work Run cancelled by the operator.",
      },
      created_at: now,
    };
    task.result_summary = "Work Run cancelled by the operator.";
    return cloneMock(workRunFromDevTask(task)) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/work-runs\/[^/]+\/resume$/) && method === "POST") {
    const [, , , projectId, , workRunId] = path.split("/");
    const task = mocks.mockDevTasks.find(
      (candidate) => candidate.project_id === projectId && candidate.id === workRunId,
    );
    if (!task) {
      return reject(404, "Work Run not found");
    }
    if (task.status !== "stale" && task.status !== "failed") {
      return reject(409, "Only stale or failed Work Runs can be resumed");
    }
    const now = new Date().toISOString();
    task.status = "running";
    task.started_at = now;
    task.finished_at = null;
    task.result_summary = "Resuming Work Run from the latest checkpoint.";
    task.latest_event = {
      id: (task.latest_event?.id ?? 0) + 1,
      event_type: "running",
      payload: {
        status: "running",
        summary: "Resuming Work Run from the latest checkpoint.",
      },
      created_at: now,
    };
    return cloneMock(workRunFromDevTask(task)) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/work-runs\/[^/]+\/review$/) && method === "POST") {
    const [, , , projectId, , workRunId] = path.split("/");
    const body: WorkRunReviewRequest = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as WorkRunReviewRequest
      : { action: "reject", reviewed_by: mocks.mockUser.username };
    const task = mocks.mockDevTasks.find(
      (candidate) => candidate.project_id === projectId && candidate.id === workRunId,
    );
    if (!task) {
      return reject(404, "Work Run not found");
    }
    const accepted = body.action === "accept" || body.action === "publish" || body.action === "apply_patch";
    const now = new Date().toISOString();
    task.status = accepted ? "applied" : "rejected";
    task.finished_at = task.finished_at ?? now;
    task.latest_event = {
      id: (task.latest_event?.id ?? 0) + 1,
      event_type: task.status,
      payload: {
        status: task.status,
        approved: accepted,
        comment: body.comment ?? null,
      },
      created_at: now,
    };
    task.result_summary = accepted
      ? "Work Run accepted from the dashboard review surface."
      : "Work Run rejected from the dashboard review surface.";
    return cloneMock(workRunFromDevTask(task)) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/prompt-tests\/[^/]+\/approve$/) && method === "POST") {
    const [, , , projectId, , testId] = path.split("/");
    const test = mocks.mockPromptTests.find(
      (candidate) => candidate.project_id === projectId && candidate.test_id === testId,
    );
    if (!test) {
      return reject(404, "Prompt test not found");
    }
    test.status = "approved";
    for (const candidate of mocks.mockPromptTests) {
      if (
        candidate.project_id === projectId
        && candidate.test_id !== testId
        && candidate.status === "pending"
        && candidate.shadow_prompt === test.shadow_prompt
      ) {
        candidate.status = "superseded";
      }
    }
    const steps = mocks.mockPromptReviewConfig.steps ?? [];
    mocks.mockPromptReviewConfig = {
      ...mocks.mockPromptReviewConfig,
      steps: steps.map((step) => (
        step.shadow_prompt === test.shadow_prompt
          ? {
              ...step,
              prompt: test.shadow_prompt,
              production_prompt: test.shadow_prompt,
              shadow_prompt: null,
            }
          : step
      )),
    };
    return cloneMock(test) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/prompt-tests\/[^/]+\/reject$/) && method === "POST") {
    const [, , , projectId, , testId] = path.split("/");
    const test = mocks.mockPromptTests.find(
      (candidate) => candidate.project_id === projectId && candidate.test_id === testId,
    );
    if (!test) {
      return reject(404, "Prompt test not found");
    }
    test.status = "rejected";
    return cloneMock(test) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/prompt-review\/candidate$/) && method === "PUT") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as PromptCandidateUpdateRequest
      : null;
    if (!body) {
      return reject(422, "Prompt candidate request is required");
    }
    const steps = mocks.mockPromptReviewConfig.steps ?? [];
    if (!steps.some((step) => step.step_id === body.step_id)) {
      return reject(404, "Pipeline step not found");
    }
    mocks.mockPromptReviewConfig = {
      ...mocks.mockPromptReviewConfig,
      steps: steps.map((step) => (
        step.step_id === body.step_id
          ? {
              ...step,
              production_prompt: step.production_prompt ?? step.prompt ?? null,
              shadow_prompt: body.shadow_prompt,
            }
          : step
      )),
    };
    return cloneMock({
      config: mocks.mockPromptReviewConfig,
      updated_step_id: body.step_id,
    } satisfies PromptCandidateUpdateResponse) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/prompt-review\/run$/) && method === "POST") {
    const projectId = path.split("/")[3] ?? "";
    const steps = mocks.mockPromptReviewConfig.steps ?? [];
    const step = steps.find((candidate) => candidate.shadow_prompt?.trim());
    if (!step?.shadow_prompt) {
      return reject(409, "Add a shadow prompt candidate before running a prompt test.");
    }
    const now = new Date().toISOString();
    const created: PromptTestRecord = {
      test_id: `prompt-test-${mocks.mockPromptTests.length + 1}`,
      project_id: projectId,
      pipeline_id: mocks.mockPromptReviewConfig.pipeline_id,
      run_at: now,
      production_prompt: step.production_prompt ?? step.prompt ?? "",
      shadow_prompt: step.shadow_prompt,
      input_sample: [],
      production_output: [],
      shadow_output: [],
      diff_count: 0,
      total_count: 0,
      status: "pending",
      created_at: now,
    };
    mocks.mockPromptTests = [created, ...mocks.mockPromptTests];
    return cloneMock({
      project_id: projectId,
      pipeline_name: mocks.mockPromptReviewConfig.pipeline_name,
      success: true,
      prompt_tests_created: 1,
      latest_prompt_tests: [created],
      error: null,
    } satisfies PromptShadowRunResponse) as T;
  }

  if (path.endsWith("/traces")) {
    return [] as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/token-usage$/)) {
    return cloneMock(mocks.mockTokenUsage) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/token-usage\/agents$/)) {
    return cloneMock(mocks.mockAgentTokenUsage) as T;
  }

  if (path.match(/^\/api\/projects\/[^/]+\/token-usage\/sessions$/)) {
    return cloneMock(mocks.mockSessionTokenUsage) as T;
  }

  if (path.match(/^\/api\/admin\/skill-governance\/users\/[^/]+$/)) {
    const username = decodeURIComponent(path.split("/")[5] ?? mocks.mockPlatformSkillUserPolicy.operator_user_id);
    if (method === "PUT") {
      const body = options?.body && typeof options.body === "string"
        ? JSON.parse(options.body) as PlatformSkillUserPolicyUpdateRequest
        : { install_grants: mocks.mockPlatformSkillUserPolicy.install_grants };
      mocks.mockPlatformSkillUserPolicy = {
        ...mocks.mockPlatformSkillUserPolicy,
        operator_user_id: username,
        install_grants: body.install_grants,
      };
    }
    return {
      ...mocks.mockPlatformSkillUserPolicy,
      operator_user_id: username,
    } as T;
  }

  if (path === "/api/admin/users") {
    if (method === "GET") {
      return mocks.mockAdminUsers as T;
    }
    return {
      user: mocks.mockAdminUsers[1] ?? mocks.mockAdminUsers[0],
      activation_url: "http://127.0.0.1:3000/activate?token=mock-admin-activation",
    } as T;
  }

  if (path.match(/^\/api\/admin\/users\/[^/]+\/reissue-activation$/) && method === "POST") {
    return {
      user: mocks.mockAdminUsers[1] ?? mocks.mockAdminUsers[0],
      activation_url: "http://127.0.0.1:3000/activate?token=mock-admin-reissue",
    } as T;
  }

  if (path.match(/^\/api\/admin\/users\/[^/]+\/status$/) && method === "PATCH") {
    const username = decodeURIComponent(path.split("/")[4] ?? "");
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as UpdateUserStatusRequest
      : { status: "disabled" } satisfies UpdateUserStatusRequest;
    const updatedUser = (mocks.mockAdminUsers.find((user) => user.username === username) ?? mocks.mockAdminUsers[0]);
    if (!updatedUser) {
      return reject(404, "User not found");
    }

    const nextUser = {
      ...updatedUser,
      status: body.status,
      activation_expires_at: body.status === "pending_activation" ? nextMockTimestamp(99) : null,
      status_changed_at: nextMockTimestamp(100),
      status_changed_by: mocks.mockUser.username,
    } satisfies AuthorizedUser;

    mocks.mockAdminUsers = mocks.mockAdminUsers.map((user) => (
      user.username === username ? nextUser : user
    ));
    notifyE2eMocksChanged();

    return {
      user: cloneMock(nextUser),
      activation_url: body.status === "pending_activation"
        ? "http://127.0.0.1:3000/activate?token=mock-admin-status"
        : null,
    } as T;
  }

  if (path === "/api/admin/invite-codes") {
    return (method === "GET" ? mocks.mockInviteCodes : mocks.mockInviteCodes[0]) as T;
  }

  if (path === "/api/admin/platform/orphaned-projects") {
    return cloneMock(mocks.mockOrphanedProjects) as T;
  }

  if (path === "/api/admin/platform/orphaned-projects/archive" && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as ArchiveOrphanedProjectsRequest
      : { project_ids: [] } as ArchiveOrphanedProjectsRequest;
    const requestedIds = new Set(body.project_ids);
    const archivedProjects = mocks.mockOrphanedProjects
      .filter((project) => requestedIds.has(project.project_id))
      .map((project) => ({
        project_id: project.project_id,
        project_name: project.project_name,
      }));
    const archivedProjectIds = archivedProjects.map((project) => project.project_id);
    const skippedProjects = body.project_ids
      .filter((projectId) => !archivedProjectIds.includes(projectId))
      .map((projectId) => ({
        project_id: projectId,
        project_name: null,
        reason: "project_not_found" as const,
        message: "Project row no longer exists.",
      }));
    mocks.mockOrphanedProjects = mocks.mockOrphanedProjects.filter(
      (project) => !requestedIds.has(project.project_id),
    );
    notifyE2eMocksChanged();
    return cloneMock({
      archived_projects: archivedProjects,
      skipped_projects: skippedProjects,
      archived_project_ids: archivedProjectIds,
      skipped_project_ids: skippedProjects.map((project) => project.project_id),
      audit_change_id: archivedProjects.length > 0 ? "admin-orphaned-projects-change-1" : null,
      audit_agent_id: archivedProjects.length > 0 ? "gateway:admin-orphaned-projects" : null,
    } satisfies ArchiveOrphanedProjectsResponse) as T;
  }

  if (path === "/api/admin/ai/models") {
    return cloneMock(mocks.mockAiModels) as T;
  }

  if (path === "/api/admin/ai/providers") {
    if (method === "GET") {
      return cloneMock({ providers: mocks.mockAiProviders } satisfies AIProviderCatalogResponse) as T;
    }

    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as AIProviderCatalogUpdateRequest
      : { providers: mocks.mockAiProviders.map((provider) => ({
        provider_id: provider.provider_id,
        enabled: provider.enabled ?? true,
        display_name: provider.display_name,
        base_url_override: provider.base_url_override ?? null,
        models: (provider.models ?? []).map((model) => ({
          model_id: model.model_id,
          enabled: model.enabled ?? true,
          display_name: model.display_name ?? null,
          input_price_usd_per_million: model.input_price_usd_per_million ?? null,
          output_price_usd_per_million: model.output_price_usd_per_million ?? null,
          cache_read_price_usd_per_million: model.cache_read_price_usd_per_million ?? null,
          cache_write_price_usd_per_million: model.cache_write_price_usd_per_million ?? null,
        })),
      })) } satisfies AIProviderCatalogUpdateRequest;

    mocks.mockAiProviders = applyProviderCatalogUpdate(mocks.mockAiProviders, body);
    mocks.mockAiModels = flattenProviderCatalogToModels(mocks.mockAiProviders);
    notifyE2eMocksChanged();
    return cloneMock({ providers: mocks.mockAiProviders } satisfies AIProviderCatalogResponse) as T;
  }

  const providerSecretMatch = path.match(/^\/api\/admin\/ai\/providers\/([^/]+)\/secret$/);
  if (providerSecretMatch) {
    const providerId = decodeURIComponent(providerSecretMatch[1] ?? "");
    if (method === "PUT") {
      const body = options?.body && typeof options.body === "string"
        ? JSON.parse(options.body) as AIProviderSecretWriteRequest
        : { secret: "" } satisfies AIProviderSecretWriteRequest;
      const updatedProvider = applyProviderSecretStateUpdate(mocks.mockAiProviders, providerId, (provider, updatedAt) => ({
        ...provider,
        secret_binding_mode: "gateway_managed",
        secret_binding_status: "configured",
        secret_masked_value: body.secret.trim() ? "********" : provider.secret_masked_value ?? "********",
        secret_last_checked_at: updatedAt,
        secret_last_rotated_at: updatedAt,
        secret_last_rotated_by: "admin",
      }));
      mocks.mockAiProviders = mocks.mockAiProviders.map((provider) => (
        provider.provider_id === providerId ? updatedProvider : provider
      ));
      notifyE2eMocksChanged();
      return cloneMock(updatedProvider) as T;
    }

    if (method === "DELETE") {
      const updatedProvider = applyProviderSecretStateUpdate(mocks.mockAiProviders, providerId, (provider, updatedAt) => ({
        ...provider,
        secret_binding_mode: provider.provider_id === "ollama" ? "runtime" : "env",
        secret_binding_status: provider.provider_id === "ollama" ? "configured" : "bound",
        secret_masked_value: null,
        secret_last_checked_at: updatedAt,
        secret_last_rotated_at: updatedAt,
        secret_last_rotated_by: "admin",
      }));
      mocks.mockAiProviders = mocks.mockAiProviders.map((provider) => (
        provider.provider_id === providerId ? updatedProvider : provider
      ));
      notifyE2eMocksChanged();
      return cloneMock(updatedProvider) as T;
    }
  }

  if (path === "/api/admin/ai/settings") {
    if (method === "GET") {
      return cloneMock(mocks.mockPlatformAiSettings) as T;
    }

    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as PlatformAISettings
      : mocks.mockPlatformAiSettings;
    mocks.mockPlatformAiSettings = {
      ...mocks.mockPlatformAiSettings,
      ...body,
    };
    notifyE2eMocksChanged();
    return cloneMock(mocks.mockPlatformAiSettings) as T;
  }

  if (path === "/api/admin/platform/queen/status") {
    return mocks.mockQueenStatus as T;
  }

  if (path === "/api/admin/platform/queen/runs") {
    return mocks.mockQueenRuns as T;
  }

  if (path.match(/^\/api\/admin\/platform\/queen\/runs\/[^/]+$/)) {
    return mocks.mockQueenRunDetail as T;
  }

  if (path === "/api/audit") {
    return mocks.mockAuditEntries as T;
  }

  if (path === "/api/templates") {
    return mocks.mockTemplates as T;
  }

  if (path === "/api/extensions/catalog") {
    const items = filterExtensionCatalog(
      mocks.mockExtensionCatalog,
      mocks.mockInstalledExtensions,
      {
        type: (url.searchParams.get("type") ?? undefined) as ExtensionCatalogRecord["extension_type"] | undefined,
        sourceType: (url.searchParams.get("source_type") ?? undefined) as ExtensionCatalogRecord["source_type"] | undefined,
        trustTier: (url.searchParams.get("trust_tier") ?? undefined) as ExtensionCatalogRecord["trust_tier"] | undefined,
        installed: parseBooleanQueryParam(url.searchParams.get("installed")),
        enabled: parseBooleanQueryParam(url.searchParams.get("enabled")),
        q: url.searchParams.get("q") ?? undefined,
        channelProvider: url.searchParams.get("channel_provider") ?? undefined,
      },
    );
    return {
      items,
      total: items.length,
    } as T;
  }

  if (path === "/api/extensions/visible-catalog") {
    const governanceByExtension = new Map(mocks.mockPlatformExtensionGovernance.map((governance) => [governance.extension_id, governance]));
    const items = mocks.mockExtensionCatalog
      .flatMap((catalog) => {
        const governance = governanceByExtension.get(catalog.extension_id);
        const entitlement = mocks.mockPlatformExtensionEntitlements.find(
          (item) => item.extension_id === catalog.extension_id && item.operator_user_id === mocks.mockUser.username,
        ) ?? null;
        const visible = mocks.mockUser.role === "admin"
          || governance?.visibility === "published"
          || governance?.visibility === "internal"
          || entitlement !== null;
        return governance && visible
          ? [{
              catalog,
              governance,
              entitlement,
              request_access_required: mocks.mockUser.role !== "admin" && entitlement === null,
            }]
          : [];
      });
    return {
      items,
      total: items.length,
    } as T;
  }

  if (path === "/api/extensions/installed") {
    return { items: mocks.mockInstalledExtensions } as T;
  }

  if (path === "/api/extensions/sources") {
    return { items: mocks.mockMarketplaceSources } as T;
  }

  if (path === "/api/extensions/governance") {
    return {
      items: mocks.mockPlatformExtensionGovernance,
      total: mocks.mockPlatformExtensionGovernance.length,
    } as T;
  }

  if (path.match(/^\/api\/extensions\/governance\/[^/]+$/) && method === "PUT") {
    const extensionId = decodeURIComponent(path.split("/")[4] ?? "");
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as UpdatePlatformExtensionGovernanceRequest
      : null;
    if (!body) {
      return reject(400, "Missing platform extension governance payload");
    }
    const now = new Date().toISOString();
    const existing = mocks.mockPlatformExtensionGovernance.find((item) => item.extension_id === extensionId);
    const entitledOperatorUserIds = mocks.mockPlatformExtensionEntitlements
      .filter((item) => item.extension_id === extensionId)
      .map((item) => item.operator_user_id)
      .sort();
    const next: PlatformExtensionGovernanceRecord = {
      extension_id: extensionId,
      visibility: body.visibility,
      entitled_operator_user_ids: entitledOperatorUserIds,
      created_at: existing?.created_at ?? now,
      updated_at: now,
      updated_by: mocks.mockUser.username,
    };
    mocks.mockPlatformExtensionGovernance = [
      ...mocks.mockPlatformExtensionGovernance.filter((item) => item.extension_id !== extensionId),
      next,
    ];
    notifyE2eMocksChanged();
    return next as T;
  }

  if (path === "/api/extensions/entitlements" && method === "GET") {
    const extensionId = url.searchParams.get("extension_id");
    const operatorUserId = url.searchParams.get("operator_user_id");
    const items = mocks.mockPlatformExtensionEntitlements.filter((item) => (
      (!extensionId || item.extension_id === extensionId) &&
      (!operatorUserId || item.operator_user_id === operatorUserId)
    ));
    return { items, total: items.length } as T;
  }

  if (path.match(/^\/api\/extensions\/entitlements\/[^/]+\/[^/]+$/) && method === "PUT") {
    const [, , , , encodedExtensionId, encodedOperatorUserId] = path.split("/");
    const extensionId = decodeURIComponent(encodedExtensionId ?? "");
    const operatorUserId = decodeURIComponent(encodedOperatorUserId ?? "");
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as UpdatePlatformExtensionEntitlementRequest
      : null;
    if (!body) {
      return reject(400, "Missing platform extension entitlement payload");
    }
    const now = new Date().toISOString();
    const existing = mocks.mockPlatformExtensionEntitlements.find(
      (item) => item.extension_id === extensionId && item.operator_user_id === operatorUserId,
    );
    const next: PlatformExtensionEntitlementRecord = {
      extension_id: extensionId,
      operator_user_id: operatorUserId,
      rights: normalizePlatformExtensionEntitlementRights(body.rights),
      created_at: existing?.created_at ?? now,
      updated_at: now,
      updated_by: mocks.mockUser.username,
    };
    mocks.mockPlatformExtensionEntitlements = [
      ...mocks.mockPlatformExtensionEntitlements.filter(
        (item) => !(item.extension_id === extensionId && item.operator_user_id === operatorUserId),
      ),
      next,
    ];
    mocks.mockPlatformExtensionGovernance = mocks.mockPlatformExtensionGovernance.map((governance) => (
      governance.extension_id === extensionId
        ? {
            ...governance,
            entitled_operator_user_ids: Array.from(new Set([
              ...(governance.entitled_operator_user_ids ?? []),
              operatorUserId,
            ])).sort(),
          }
        : governance
    ));
    notifyE2eMocksChanged();
    return next as T;
  }

  if (path.match(/^\/api\/extensions\/entitlements\/[^/]+\/[^/]+$/) && method === "DELETE") {
    const [, , , , encodedExtensionId, encodedOperatorUserId] = path.split("/");
    const extensionId = decodeURIComponent(encodedExtensionId ?? "");
    const operatorUserId = decodeURIComponent(encodedOperatorUserId ?? "");
    const existing = mocks.mockPlatformExtensionEntitlements.find(
      (item) => item.extension_id === extensionId && item.operator_user_id === operatorUserId,
    );
    if (!existing) {
      return reject(404, "Platform extension entitlement not found");
    }
    mocks.mockPlatformExtensionEntitlements = mocks.mockPlatformExtensionEntitlements.filter(
      (item) => !(item.extension_id === extensionId && item.operator_user_id === operatorUserId),
    );
    mocks.mockPlatformExtensionGovernance = mocks.mockPlatformExtensionGovernance.map((governance) => (
      governance.extension_id === extensionId
        ? {
            ...governance,
            entitled_operator_user_ids: (governance.entitled_operator_user_ids ?? [])
              .filter((item) => item !== operatorUserId),
          }
        : governance
    ));
    notifyE2eMocksChanged();
    return existing as T;
  }

  if (path.match(/^\/api\/extensions\/projects\/[^/]+\/authorized$/)) {
    const projectId = path.split("/")[4] ?? mocks.mockProjectDetail.project_id;
    const projectDetail = mocks.mockProjectDetail.project_id === projectId ? mocks.mockProjectDetail : null;
    if (!projectDetail) {
      return reject(404, `Unknown mock project: ${projectId}`);
    }
    const extensionAssignments = [
      ...(projectDetail.keeper_extension_assignments ?? []),
      ...projectDetail.scouts.flatMap((scout) => scout.extension_assignments ?? []),
    ];
    const items = mocks.mockExtensionCatalog
      .map((catalog) => {
        const governance = mocks.mockPlatformExtensionGovernance.find((item) => item.extension_id === catalog.extension_id);
        const entitlement = mocks.mockPlatformExtensionEntitlements.find(
          (item) => item.extension_id === catalog.extension_id && item.operator_user_id === mocks.mockUser.username,
        ) ?? (mocks.mockUser.role === "admin" ? buildImplicitAdminEntitlement(catalog.extension_id, mocks.mockUser.username) : null);
        if (mocks.mockUser.role !== "admin" && (!governance || !entitlement)) {
          return null;
        }
        if (!catalog) {
          return null;
        }
        return {
          catalog,
          installed: mocks.mockInstalledExtensions.find((entry) => entry.extension_id === catalog.extension_id) ?? null,
          entitlement,
          assignments: extensionAssignments.filter((assignment) => assignment.extension_id === catalog.extension_id),
        };
      })
      .filter((item): item is NonNullable<typeof item> => item !== null);
    return {
      project_id: projectId,
      items,
      total: items.length,
    } as T;
  }

  if (path.match(/^\/api\/extensions\/projects\/[^/]+\/authorizations(?:\/[^/]+)?$/)) {
    return reject(
      410,
      "Project extension authorizations are retired. Grant extension permissions to PM users instead.",
    );
  }

  if (path === "/api/extensions/install" && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as InstallExtensionRequest
      : null;
    const installed = body
      ? createInstalledExtensionRecord(
        mocks.mockExtensionCatalog,
        mocks.mockInstalledExtensions,
        body,
        mocks.mockUser.username,
      )
      : null;
    if (installed) {
      mocks.mockInstalledExtensions = upsertInstalledExtension(mocks.mockInstalledExtensions, installed);
    }
    notifyE2eMocksChanged();
    return {
      extension_id: body?.extension_id ?? installed?.extension_id ?? "plugin.alpha",
      version: body?.version ?? installed?.version ?? "1.0.0",
      install_state: installed?.install_state ?? "installed",
    } as T;
  }

  if (path.match(/^\/api\/extensions\/[^/]+\/enable$/) && method === "POST") {
    const extensionId = path.split("/")[3] ?? "plugin.alpha";
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as SetExtensionEnabledRequest
      : { enabled: true };
    const installed = setInstalledExtensionEnabled(
      mocks.mockInstalledExtensions,
      extensionId,
      body.enabled,
    );
    if (installed) {
      mocks.mockInstalledExtensions = upsertInstalledExtension(mocks.mockInstalledExtensions, installed);
    }
    if (!body.enabled) {
      revokeMockStarterExtensionSkills(mocks, extensionId);
    }
    notifyE2eMocksChanged();
    return {
      extension_id: extensionId,
      version: installed?.version ?? "1.0.0",
      install_state: installed?.install_state ?? "installed",
      enabled: body.enabled,
    } as T;
  }

  if (path === "/api/extensions/assign" && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as AssignExtensionRequest
      : null;
    if (!body) {
      return reject(400, "Missing assignment payload");
    }
    applyMockStarterExtensionAssignment(mocks, body);
    notifyE2eMocksChanged();
    return {
      project_id: body.project_id,
      extension_id: body.extension_id,
      version: body.version,
      assignment_type: body.assignment_type,
      agent_id: body.agent_id ?? null,
      enabled: true,
      assigned_at: "2025-06-01T08:30:00Z",
      assigned_by: mocks.mockUser.username,
    } as T;
  }

  if (path === "/api/extensions/assign/version" && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as UpdateExtensionAssignmentVersionRequest
      : null;
    if (!body) {
      return reject(400, "Missing version update payload");
    }
    const response = updateMockExtensionAssignmentVersion(mocks, body);
    notifyE2eMocksChanged();
    return response as T;
  }

  if (path === "/api/extensions/unassign" && method === "POST") {
    const body = options?.body && typeof options.body === "string"
      ? JSON.parse(options.body) as UnassignExtensionRequest
      : null;
    if (!body) {
      return reject(400, "Missing unassign payload");
    }
    unassignMockStarterExtension(mocks, body);
    notifyE2eMocksChanged();
    return {
      project_id: body.project_id,
      extension_id: body.extension_id,
      version: "0.9.0",
      assignment_type: body.assignment_type,
      agent_id: body.agent_id ?? null,
      enabled: false,
      assigned_at: "2025-06-01T08:30:00Z",
      assigned_by: mocks.mockUser.username,
    } as T;
  }

  return reject(404, `Unhandled mock path: ${path}`);
}

// ============================================================================
// Projects API
// ============================================================================

export const projectsApi = {
  list: (scope?: { statuses?: ProjectSummary["status"][] }): Promise<ProjectSummary[]> =>
    apiClient.GET("/api/projects", {
      params: {
        query: scope?.statuses && scope.statuses.length > 0
          ? { status: scope.statuses }
          : {},
      },
    }),

  create: (data: CreateProjectRequest): Promise<ProjectSummary> =>
    apiClient.POST("/api/projects", { body: data }),

  get: (id: string): Promise<ProjectDetail> =>
    apiClient.GET("/api/projects/{project_id}", {
      params: { path: { project_id: id } },
    }),

  getAiSettings: (id: string): Promise<ProjectAISettingsResponse> =>
    apiClient.GET("/api/projects/{project_id}/ai-settings", {
      params: { path: { project_id: id } },
    }),

  updateAiSettings: (id: string, data: ProjectAISettings): Promise<ProjectAISettingsResponse> =>
    apiClient.PUT("/api/projects/{project_id}/ai-settings", {
      params: { path: { project_id: id } },
      body: data,
    }),

  getSkillPolicy: (id: string): Promise<ProjectSkillPolicyInfo> =>
    apiClient.GET("/api/projects/{project_id}/skill-policy", {
      params: { path: { project_id: id } },
    }),

  updateSkillPolicy: (id: string, data: ProjectSkillPolicyUpdateRequest): Promise<ProjectSkillPolicyInfo> =>
    apiClient.PUT("/api/projects/{project_id}/skill-policy", {
      params: { path: { project_id: id } },
      body: data,
    }),

  getSkillCatalog: (
    id: string,
    targetAgentRole: "keeper" | "scout",
  ): Promise<ProjectSkillCatalogResponse> =>
    apiClient.GET("/api/projects/{project_id}/skills/catalog", {
      params: {
        path: { project_id: id },
        query: {
          target_agent_role: targetAgentRole,
        },
      },
    }),

  installSkill: (id: string, data: ProjectSkillInstallRequest): Promise<ProjectSkillInstallResponse> =>
    apiClient.POST("/api/projects/{project_id}/skills/install", {
      params: { path: { project_id: id } },
      body: data,
    }),

  upgradeSkill: (id: string, data: ProjectSkillUpgradeRequest): Promise<ProjectSkillUpgradeResponse> =>
    apiClient.POST("/api/projects/{project_id}/skills/upgrade", {
      params: { path: { project_id: id } },
      body: data,
    }),

  removeSkill: (id: string, data: ProjectSkillRemoveRequest): Promise<ProjectSkillRemoveResponse> =>
    apiClient.POST("/api/projects/{project_id}/skills/remove", {
      params: { path: { project_id: id } },
      body: data,
    }),

  getInstalledSkillContent: (
    id: string,
    skillName: string,
    targetAgentId: string,
  ): Promise<ProjectInstalledSkillContentInfo> =>
    apiClient.GET("/api/projects/{project_id}/skills/installed/{skill_name}/content", {
      params: {
        path: { project_id: id, skill_name: skillName },
        query: { target_agent_id: targetAgentId },
      },
    }),

  updateInstalledSkillContent: (
    id: string,
    skillName: string,
    data: ProjectInstalledSkillContentUpdateRequest,
  ): Promise<ProjectInstalledSkillContentInfo> =>
    apiClient.PUT("/api/projects/{project_id}/skills/installed/{skill_name}/content", {
      params: { path: { project_id: id, skill_name: skillName } },
      body: data,
    }),

  getEffectiveAgentAiSettings: (
    id: string,
    agentId: string,
  ): Promise<EffectiveAgentAISettings> =>
    apiClient.GET("/api/projects/{project_id}/agents/{agent_id}/ai-settings/effective", {
      params: { path: { project_id: id, agent_id: agentId } },
    }),

  getEffectiveAiSettingsSummary: (
    id: string,
  ): Promise<ProjectEffectiveAISettingsSummary> =>
    apiClient.GET("/api/projects/{project_id}/agents/ai-settings/effective-summary", {
      params: { path: { project_id: id } },
    }),

  getMetrics: (id: string, metricName = "signal_count", days = 7): Promise<MetricsData> =>
    apiClient.GET("/api/projects/{project_id}/metrics", {
      params: {
        path: { project_id: id },
        query: { metric_name: metricName, days },
      },
    }),

  getChanges: (
    id: string,
    limit = 50,
    offset = 0,
    changeType?: string,
    agentId?: string,
    triggeredBy?: string,
    dateFrom?: string,
    dateTo?: string,
  ): Promise<ChangeRecordPage> => {
    return apiClient.GET("/api/projects/{project_id}/changes", {
      params: {
        path: { project_id: id },
        query: {
          limit,
          offset,
          change_type: changeType,
          agent_id: agentId,
          triggered_by: triggeredBy,
          date_from: dateFrom,
          date_to: dateTo,
        },
      },
    });
  },

  listOperationalActions: (
    id: string,
    params?: {
      status?: string;
      limit?: number;
      offset?: number;
      includeLegacy?: boolean;
    },
  ): Promise<OperationalActionProposalPage> =>
    apiClient.GET("/api/projects/{project_id}/operational-actions", {
      params: {
        path: { project_id: id },
        query: {
          status: params?.status,
          limit: params?.limit,
          offset: params?.offset,
          include_legacy: params?.includeLegacy,
        },
      },
    }),

  getOperationalAction: (
    id: string,
    proposalId: string,
  ): Promise<OperationalActionProposalRecord> =>
    apiClient.GET("/api/projects/{project_id}/operational-actions/{proposal_id}", {
      params: { path: { project_id: id, proposal_id: proposalId } },
    }),

  getOperationalActionWorkRunIntent: (
    id: string,
    proposalId: string,
  ): Promise<OperationalActionWorkRunIntent> =>
    apiClient.GET("/api/projects/{project_id}/operational-actions/{proposal_id}/work-run-intent", {
      params: { path: { project_id: id, proposal_id: proposalId } },
    }),

  listOperationalFindings: (
    id: string,
    params?: { status?: string; limit?: number; offset?: number },
  ): Promise<OperationalFindingPage> =>
    apiClient.GET("/api/projects/{project_id}/operational-findings", {
      params: {
        path: { project_id: id },
        query: {
          status: params?.status,
          limit: params?.limit,
          offset: params?.offset,
        },
      },
    }),

  listOperationalExecutions: (
    id: string,
    params?: { proposalId?: number; status?: string; limit?: number; offset?: number },
  ): Promise<OperationalActionExecutionPage> =>
    apiClient.GET("/api/projects/{project_id}/operational-executions", {
      params: {
        path: { project_id: id },
        query: {
          proposal_id: params?.proposalId,
          status: params?.status,
          limit: params?.limit,
          offset: params?.offset,
        },
      },
    }),

  recordOperationalOutcome: (
    id: string,
    executionId: string,
    request: OperationalOutcomeUpdateRequest,
  ): Promise<OperationalOutcomeRecord> =>
    apiClient.POST("/api/projects/{project_id}/operational-executions/{execution_id}/outcome", {
      params: { path: { project_id: id, execution_id: executionId } },
      body: request,
    }),

  syncOperationalOutcome: (
    id: string,
    executionId: string,
  ): Promise<OperationalOutcomeRecord> =>
    apiClient.POST("/api/projects/{project_id}/operational-executions/{execution_id}/outcome/sync", {
      params: { path: { project_id: id, execution_id: executionId } },
    }),

  retryOperationalExecution: (
    id: string,
    executionId: string,
    request: OperationalExecutionRetryRequest = {},
  ): Promise<ChangeDecisionResult> =>
    apiClient.POST("/api/projects/{project_id}/operational-executions/{execution_id}/retry", {
      params: { path: { project_id: id, execution_id: executionId } },
      body: request,
    }),

  getOperationalActionSettings: (
    id: string,
  ): Promise<ProjectOperationalActionSettingsInfo> =>
    apiClient.GET("/api/projects/{project_id}/operational-action-settings", {
      params: { path: { project_id: id } },
    }),

  updateOperationalActionSettings: (
    id: string,
    request: ProjectOperationalActionSettingsUpdateRequest,
  ): Promise<ProjectOperationalActionSettingsInfo> =>
    apiClient.PUT("/api/projects/{project_id}/operational-action-settings", {
      params: { path: { project_id: id } },
      body: request,
    }),

  installOperationalActionPack: (
    id: string,
    request: OperationalPackInstallRequest,
  ): Promise<OperationalPackInstallationRecord> =>
    apiClient.POST("/api/projects/{project_id}/operational-action-packs/installations", {
      params: { path: { project_id: id } },
      body: request,
    }),

  updateOperationalActionPackInstallation: (
    id: string,
    packId: string,
    request: OperationalPackInstallationUpdateRequest,
  ): Promise<OperationalPackInstallationRecord> =>
    apiClient.PATCH("/api/projects/{project_id}/operational-action-packs/installations/{pack_id}", {
      params: { path: { project_id: id, pack_id: packId } },
      body: request,
    }),

  getConnectors: (
    id: string,
  ): Promise<ProjectConnectorSettingsInfo> =>
    apiClient.GET("/api/projects/{project_id}/connectors", {
      params: { path: { project_id: id } },
    }),

  installConnector: (
    id: string,
    request: ConnectorInstallationRequest,
  ): Promise<ConnectorInstallationRecord> =>
    apiClient.POST("/api/projects/{project_id}/connectors/installations", {
      params: { path: { project_id: id } },
      body: request,
    }),

  createConnectorTargetBinding: (
    id: string,
    request: ConnectorTargetBindingCreateRequest,
  ): Promise<ConnectorTargetBindingRecord> =>
    apiClient.POST("/api/projects/{project_id}/connectors/target-bindings", {
      params: { path: { project_id: id } },
      body: request,
    }),

  updateConnectorTargetBinding: (
    id: string,
    bindingId: string,
    request: ConnectorTargetBindingUpdateRequest,
  ): Promise<ConnectorTargetBindingRecord> =>
    apiClient.PATCH("/api/projects/{project_id}/connectors/target-bindings/{binding_id}", {
      params: { path: { project_id: id, binding_id: bindingId } },
      body: request,
    }),

  createSourceBinding: (
    id: string,
    request: SourceBindingCreateRequest,
  ): Promise<SourceBindingRecord> =>
    apiClient.POST("/api/projects/{project_id}/connectors/source-bindings", {
      params: { path: { project_id: id } },
      body: request,
    }),

  updateSourceBinding: (
    id: string,
    bindingId: string,
    request: SourceBindingUpdateRequest,
  ): Promise<SourceBindingRecord> =>
    apiClient.PATCH("/api/projects/{project_id}/connectors/source-bindings/{binding_id}", {
      params: { path: { project_id: id, binding_id: bindingId } },
      body: request,
    }),

  listEntities: (
    id: string,
    params?: { entityType?: string },
  ): Promise<ProjectEntityPage> =>
    apiClient.GET("/api/projects/{project_id}/entities", {
      params: {
        path: { project_id: id },
        query: { entity_type: params?.entityType },
      },
    }),

  createEntity: (
    id: string,
    request: ProjectEntityCreateRequest,
  ): Promise<ProjectEntityRecord> =>
    apiClient.POST("/api/projects/{project_id}/entities", {
      params: { path: { project_id: id } },
      body: request,
    }),

  updateEntity: (
    id: string,
    entityId: string,
    request: ProjectEntityUpdateRequest,
  ): Promise<ProjectEntityRecord> =>
    apiClient.PATCH("/api/projects/{project_id}/entities/{entity_id}", {
      params: { path: { project_id: id, entity_id: entityId } },
      body: request,
    }),

  createEntityAlias: (
    id: string,
    entityId: string,
    request: ProjectEntityAliasCreateRequest,
  ): Promise<ProjectEntityAliasRecord> =>
    apiClient.POST("/api/projects/{project_id}/entities/{entity_id}/aliases", {
      params: { path: { project_id: id, entity_id: entityId } },
      body: request,
    }),

  reviewChange: (
    id: string,
    changeId: string,
    request: ChangeDecisionRequest,
  ): Promise<ChangeDecisionResult> =>
    apiClient.POST("/api/projects/{project_id}/changes/{change_id}/review", {
      params: { path: { project_id: id, change_id: Number(changeId) } },
      body: request,
    }),

  listPostRunReviewCandidates: (
    id: string,
    params?: {
      status?: PostRunReviewCandidate["status"];
      candidateType?: PostRunReviewCandidate["candidate_type"];
      runId?: string;
      limit?: number;
    },
  ): Promise<PostRunReviewCandidate[]> =>
    apiClient.GET("/api/projects/{project_id}/post-run-review/candidates", {
      params: {
        path: { project_id: id },
        query: {
          status: params?.status,
          candidate_type: params?.candidateType,
          run_id: params?.runId,
          limit: params?.limit,
        },
      },
    }),

  getPostRunReviewCandidate: (id: string, candidateId: string): Promise<PostRunReviewCandidate> =>
    apiClient.GET("/api/projects/{project_id}/post-run-review/candidates/{candidate_id}", {
      params: { path: { project_id: id, candidate_id: candidateId } },
    }),

  getPostRunReviewSummary: (id: string): Promise<PostRunReviewQueueSummary> =>
    apiClient.GET("/api/projects/{project_id}/post-run-review/summary", {
      params: { path: { project_id: id } },
    }),

  reviewPostRunReviewCandidate: (
    id: string,
    candidateId: string,
    request: PostRunReviewDecisionRequest,
  ): Promise<PostRunReviewDecisionResult> =>
    apiClient.POST("/api/projects/{project_id}/post-run-review/candidates/{candidate_id}/review", {
      params: { path: { project_id: id, candidate_id: candidateId } },
      body: request,
    }),

  listSkillEvolutionCandidates: (
    id: string,
    params?: {
      status?: SkillEvolutionCandidate["status"];
      candidateType?: PostRunReviewCandidate["candidate_type"];
      runId?: string;
      limit?: number;
    },
  ): Promise<SkillEvolutionCandidate[]> =>
    apiClient.GET("/api/projects/{project_id}/skill-evolution/candidates", {
      params: {
        path: { project_id: id },
        query: {
          status: params?.status,
          candidate_type: params?.candidateType,
          run_id: params?.runId,
          limit: params?.limit,
        },
      },
    }),

  getSkillEvolutionCandidate: (id: string, candidateId: string): Promise<SkillEvolutionCandidate> =>
    apiClient.GET("/api/projects/{project_id}/skill-evolution/candidates/{candidate_id}", {
      params: { path: { project_id: id, candidate_id: candidateId } },
    }),

  getSkillEvolutionSummary: (id: string): Promise<SkillEvolutionQueueSummary> =>
    apiClient.GET("/api/projects/{project_id}/skill-evolution/summary", {
      params: { path: { project_id: id } },
    }),

  reviewSkillEvolutionCandidate: (
    id: string,
    candidateId: string,
    request: SkillEvolutionDecisionRequest,
  ): Promise<SkillEvolutionDecisionResult> =>
    apiClient.POST("/api/projects/{project_id}/skill-evolution/candidates/{candidate_id}/review", {
      params: { path: { project_id: id, candidate_id: candidateId } },
      body: request,
    }),

  getSignals: (id: string, status?: string, limit = 50): Promise<SignalRecord[]> => {
    return apiClient.GET("/api/projects/{project_id}/signals", {
      params: {
        path: { project_id: id },
        query: { limit, status },
      },
    });
  },

  listPromptTests: (id: string, limit = 20): Promise<PromptTestRecord[]> =>
    apiClient.GET("/api/projects/{project_id}/prompt-tests", {
      params: {
        path: { project_id: id },
        query: { limit },
      },
    }),

  getPromptReviewConfig: (id: string): Promise<PromptReviewConfig> =>
    apiClient.GET("/api/projects/{project_id}/prompt-review/config", {
      params: { path: { project_id: id } },
    }),

  updatePromptCandidate: (
    id: string,
    data: PromptCandidateUpdateRequest,
  ): Promise<PromptCandidateUpdateResponse> =>
    apiClient.PUT("/api/projects/{project_id}/prompt-review/candidate", {
      params: { path: { project_id: id } },
      body: data,
    }),

  runPromptShadowTest: (id: string): Promise<PromptShadowRunResponse> =>
    apiClient.POST("/api/projects/{project_id}/prompt-review/run", {
      params: { path: { project_id: id } },
    }),

  listDevTasks: (
    id: string,
    params?: { limit?: number; status?: string },
  ): Promise<ProjectDevTaskInfo[]> =>
    apiClient.GET("/api/projects/{project_id}/dev-tasks", {
      params: {
        path: { project_id: id },
        query: {
          limit: params?.limit,
          status: params?.status,
        },
      },
    }),

  createDevTask: (
    id: string,
    data: ProjectDevTaskCreateRequest,
  ): Promise<ProjectDevTaskInfo> =>
    apiClient.POST("/api/projects/{project_id}/dev-tasks", {
      params: { path: { project_id: id } },
      body: data,
    }),

  getDevTask: (id: string, taskId: string): Promise<ProjectDevTaskInfo> =>
    apiClient.GET("/api/projects/{project_id}/dev-tasks/{task_id}", {
      params: { path: { project_id: id, task_id: taskId } },
    }),

  listDevTaskArtifacts: (id: string, taskId: string): Promise<DevTaskArtifactInfo[]> =>
    apiClient.GET("/api/projects/{project_id}/dev-tasks/{task_id}/artifacts", {
      params: { path: { project_id: id, task_id: taskId } },
    }),

  getDevTaskArtifactContent: (
    id: string,
    taskId: string,
    artifactId: string,
  ): Promise<DevTaskArtifactContent> =>
    apiClient.GET("/api/projects/{project_id}/dev-tasks/{task_id}/artifacts/content", {
      params: {
        path: { project_id: id, task_id: taskId },
        query: { artifact_id: artifactId },
      },
    }),

  listDevTaskRuntimeEvents: (
    id: string,
    taskId: string,
    after = 0,
  ): Promise<DevTaskRuntimeEventPage> =>
    apiClient.GET("/api/projects/{project_id}/dev-tasks/{task_id}/runtime-events", {
      params: {
        path: { project_id: id, task_id: taskId },
        query: { after },
      },
    }),

  approveDevTask: (
    id: string,
    taskId: string,
    data: DevTaskApprovalRequest,
  ): Promise<ProjectDevTaskInfo> =>
    apiClient.POST("/api/projects/{project_id}/dev-tasks/{task_id}/approval", {
      params: { path: { project_id: id, task_id: taskId } },
      body: data,
    }),

  listWorkRuns: (
    id: string,
    params?: { limit?: number; status?: string },
  ): Promise<WorkRunInfo[]> =>
    apiClient.GET("/api/projects/{project_id}/work-runs", {
      params: {
        path: { project_id: id },
        query: {
          limit: params?.limit,
          status: params?.status,
        },
      },
    }),

  createWorkRun: (
    id: string,
    data: WorkRunCreateRequest,
  ): Promise<WorkRunInfo> =>
    apiClient.POST("/api/projects/{project_id}/work-runs", {
      params: { path: { project_id: id } },
      body: data,
    }),

  getWorkRun: (id: string, workRunId: string): Promise<WorkRunInfo> =>
    apiClient.GET("/api/projects/{project_id}/work-runs/{work_run_id}", {
      params: { path: { project_id: id, work_run_id: workRunId } },
    }),

  listWorkRunArtifacts: (id: string, workRunId: string): Promise<WorkRunArtifactInfo[]> =>
    apiClient.GET("/api/projects/{project_id}/work-runs/{work_run_id}/artifacts", {
      params: { path: { project_id: id, work_run_id: workRunId } },
    }),

  getWorkRunArtifactContent: (
    id: string,
    workRunId: string,
    artifactId: string,
  ): Promise<WorkRunArtifactContent> =>
    apiClient.GET("/api/projects/{project_id}/work-runs/{work_run_id}/artifacts/content", {
      params: {
        path: { project_id: id, work_run_id: workRunId },
        query: { artifact_id: artifactId },
      },
    }),

  listWorkRunRuntimeEvents: (
    id: string,
    workRunId: string,
    after = 0,
  ): Promise<WorkRunRuntimeEventPage> =>
    apiClient.GET("/api/projects/{project_id}/work-runs/{work_run_id}/runtime-events", {
      params: {
        path: { project_id: id, work_run_id: workRunId },
        query: { after },
      },
    }),

  reviewWorkRun: (
    id: string,
    workRunId: string,
    data: WorkRunReviewRequest,
  ): Promise<WorkRunInfo> =>
    apiClient.POST("/api/projects/{project_id}/work-runs/{work_run_id}/review", {
      params: { path: { project_id: id, work_run_id: workRunId } },
      body: data,
    }),

  cancelWorkRun: (
    id: string,
    workRunId: string,
  ): Promise<WorkRunInfo> =>
    apiClient.POST("/api/projects/{project_id}/work-runs/{work_run_id}/cancel", {
      params: { path: { project_id: id, work_run_id: workRunId } },
    }),

  requeueWorkRun: (
    id: string,
    workRunId: string,
  ): Promise<WorkRunInfo> =>
    apiClient.POST("/api/projects/{project_id}/work-runs/{work_run_id}/requeue", {
      params: { path: { project_id: id, work_run_id: workRunId } },
    }),

  resumeWorkRun: (
    id: string,
    workRunId: string,
  ): Promise<WorkRunInfo> =>
    apiClient.POST("/api/projects/{project_id}/work-runs/{work_run_id}/resume", {
      params: { path: { project_id: id, work_run_id: workRunId } },
    }),

  listSessions: (
    id: string,
    params?: { agentId?: string; source?: string; limit?: number; offset?: number },
  ): Promise<ConversationSessionListItem[]> => {
    return apiClient.GET("/api/projects/{project_id}/sessions", {
      params: {
        path: { project_id: id },
        query: {
          agent_id: params?.agentId,
          source: params?.source,
          limit: params?.limit,
          offset: params?.offset,
        },
      },
    });
  },

  getSession: (id: string, sessionId: string): Promise<ConversationSessionDetail> =>
    apiClient.GET("/api/projects/{project_id}/sessions/{session_id}", {
      params: { path: { project_id: id, session_id: sessionId } },
    }),

  listSessionMessages: (
    id: string,
    sessionId: string,
    params?: { beforeMessageId?: string; limit?: number },
  ): Promise<ConversationMessagePage> =>
    apiClient.GET("/api/projects/{project_id}/sessions/{session_id}/messages", {
      params: {
        path: { project_id: id, session_id: sessionId },
        query: {
          before_message_id: params?.beforeMessageId,
          limit: params?.limit,
        },
      },
    }),

  listRuns: (
    id: string,
    params?: { agentId?: string; status?: string; limit?: number; offset?: number },
  ): Promise<AgentRunPage> => {
    return apiClient.GET("/api/projects/{project_id}/runs", {
      params: {
        path: { project_id: id },
        query: {
          agent_id: params?.agentId,
          status: params?.status,
          limit: params?.limit,
          offset: params?.offset,
        },
      },
    });
  },

  getRun: (id: string, runId: string): Promise<AgentRunDetail> =>
    apiClient.GET("/api/projects/{project_id}/runs/{run_id}", {
      params: { path: { project_id: id, run_id: runId } },
    }),

  resumeRunApproval: (
    id: string,
    runId: string,
    data: RuntimeApprovalResumeRequest,
  ): Promise<RuntimeApprovalResumeResponse> =>
    apiClient.POST("/api/projects/{project_id}/runs/{run_id}/approval-resume", {
      params: { path: { project_id: id, run_id: runId } },
      body: data,
    }),

  createKeeperPairingCode: (id: string): Promise<KeeperPairingCodeInfo> =>
    apiClient.POST("/api/projects/{project_id}/keeper-pairing-code", {
      params: { path: { project_id: id } },
    }),

  createKeeperSession: (
    id: string,
    data: PostSessionMessageRequest,
  ): Promise<ConversationSessionDetail> =>
    apiClient.POST("/api/projects/{project_id}/keeper-sessions", {
      params: { path: { project_id: id } },
      body: data,
    }),

  postSessionMessage: (
    id: string,
    sessionId: string,
    data: PostSessionMessageRequest,
  ): Promise<ConversationSessionDetail> =>
    apiClient.POST("/api/projects/{project_id}/sessions/{session_id}/messages", {
      params: { path: { project_id: id, session_id: sessionId } },
      body: data,
    }),

  createLocalChatRoom: (
    id: string,
    data: CreateLocalChatRoomRequest,
  ): Promise<LocalChatRoomDetail> =>
    apiClient.POST("/api/projects/{project_id}/local-chat/rooms", {
      params: { path: { project_id: id } },
      body: data,
    }),

  listLocalChatRooms: (id: string): Promise<LocalChatRoomSummary[]> =>
    apiClient.GET("/api/projects/{project_id}/local-chat/rooms", {
      params: { path: { project_id: id } },
    }),

  getLocalChatRoom: (
    id: string,
    roomId: string,
  ): Promise<LocalChatRoomDetail> =>
    apiClient.GET("/api/projects/{project_id}/local-chat/rooms/{room_id}", {
      params: { path: { project_id: id, room_id: roomId } },
    }),

  postLocalChatRoomMessage: (
    id: string,
    roomId: string,
    data: PostLocalChatRoomMessageRequest,
  ): Promise<LocalChatRoomDetail> =>
    apiClient.POST("/api/projects/{project_id}/local-chat/rooms/{room_id}/messages", {
      params: { path: { project_id: id, room_id: roomId } },
      body: data,
    }),

  getTokenUsage: (id: string, days = 7, agentId?: string): Promise<TokenUsageDayRow[]> => {
    return apiClient.GET("/api/projects/{project_id}/token-usage", {
      params: {
        path: { project_id: id },
        query: { days, agent_id: agentId },
      },
    });
  },

  getAgentTokenUsage: (id: string, days = 7): Promise<TokenUsageScopeRow[]> =>
    apiClient.GET("/api/projects/{project_id}/token-usage/agents", {
      params: {
        path: { project_id: id },
        query: { days },
      },
    }),

  getSessionTokenUsage: (id: string, days = 7): Promise<TokenUsageScopeRow[]> =>
    apiClient.GET("/api/projects/{project_id}/token-usage/sessions", {
      params: {
        path: { project_id: id },
        query: { days },
      },
    }),

  getAccountTokenUsage: (days = 7): Promise<TokenUsageDayRow[]> =>
    apiClient.GET("/api/projects/account-token-usage", {
      params: { query: { days } },
    }),

  getAccountProjectTokenUsage: (days = 7): Promise<TokenUsageScopeRow[]> =>
    apiClient.GET("/api/projects/account-token-usage/projects", {
      params: { query: { days } },
    }),

  listTraces: (id: string, days = 7, limit = 50): Promise<TraceListItem[]> =>
    apiClient.GET("/api/projects/{project_id}/traces", {
      params: {
        path: { project_id: id },
        query: { days, limit },
      },
    }),

  getTrace: (id: string, traceId: string): Promise<TraceDetail> =>
    apiClient.GET("/api/projects/{project_id}/traces/{trace_id}", {
      params: { path: { project_id: id, trace_id: traceId } },
    }),

  approvePromptTest: (id: string, testId: string): Promise<PromptTestRecord> =>
    apiClient.POST("/api/projects/{project_id}/prompt-tests/{test_id}/approve", {
      params: { path: { project_id: id, test_id: testId } },
    }),

  rejectPromptTest: (id: string, testId: string): Promise<PromptTestRecord> =>
    apiClient.POST("/api/projects/{project_id}/prompt-tests/{test_id}/reject", {
      params: { path: { project_id: id, test_id: testId } },
    }),
};

// ============================================================================
// Extensions API
// ============================================================================

type ExtensionCatalogParams = {
  type?: ExtensionCatalogRecord["extension_type"];
  sourceType?: ExtensionCatalogRecord["source_type"];
  trustTier?: ExtensionCatalogRecord["trust_tier"];
  installed?: boolean;
  enabled?: boolean;
  q?: string;
  channelProvider?: string;
};

export const extensionsApi = {
  listCatalog: (params?: ExtensionCatalogParams): Promise<ListExtensionCatalogResponse> => {
    return apiClient.GET("/api/extensions/catalog", {
      params: {
        query: {
          type: params?.type,
          source_type: params?.sourceType,
          trust_tier: params?.trustTier,
          installed: params?.installed,
          enabled: params?.enabled,
          q: params?.q,
          channel_provider: params?.channelProvider,
        },
      },
    });
  },

  listInstalled: (): Promise<ListInstalledExtensionsResponse> =>
    apiClient.GET("/api/extensions/installed"),

  listSources: (): Promise<ListMarketplaceSourcesResponse> =>
    apiClient.GET("/api/extensions/sources"),

  listGovernance: (): Promise<ListPlatformExtensionGovernanceResponse> =>
    apiClient.GET("/api/extensions/governance"),

  updateGovernance: (
    extensionId: string,
    data: UpdatePlatformExtensionGovernanceRequest,
  ): Promise<PlatformExtensionGovernanceRecord> =>
    apiClient.PUT("/api/extensions/governance/{extension_id}", {
      params: { path: { extension_id: extensionId } },
      body: data,
    }),

  listEntitlements: (params?: {
    extensionId?: string;
    operatorUserId?: string;
  }): Promise<ListPlatformExtensionEntitlementsResponse> =>
    apiClient.GET("/api/extensions/entitlements", {
      params: {
        query: {
          extension_id: params?.extensionId,
          operator_user_id: params?.operatorUserId,
        },
      },
    }),

  updateEntitlement: (
    extensionId: string,
    operatorUserId: string,
    data: UpdatePlatformExtensionEntitlementRequest,
  ): Promise<PlatformExtensionEntitlementRecord> =>
    apiClient.PUT("/api/extensions/entitlements/{extension_id}/{operator_user_id}", {
      params: { path: { extension_id: extensionId, operator_user_id: operatorUserId } },
      body: data,
    }),

  deleteEntitlement: (
    extensionId: string,
    operatorUserId: string,
  ): Promise<PlatformExtensionEntitlementRecord> =>
    apiClient.DELETE("/api/extensions/entitlements/{extension_id}/{operator_user_id}", {
      params: { path: { extension_id: extensionId, operator_user_id: operatorUserId } },
    }),

  listVisibleCatalog: (): Promise<ListVisibleExtensionCatalogResponse> =>
    apiClient.GET("/api/extensions/visible-catalog"),

  listProjectUsable: (projectId: string): Promise<ListAuthorizedProjectExtensionsResponse> =>
    apiClient.GET("/api/extensions/projects/{project_id}/authorized", {
      params: { path: { project_id: projectId } },
    }),

  install: (data: InstallExtensionRequest): Promise<InstallExtensionResponse> =>
    apiClient.POST("/api/extensions/install", { body: data }),

  setEnabled: (
    extensionId: string,
    data: SetExtensionEnabledRequest,
  ): Promise<SetExtensionEnabledResponse> =>
    apiClient.POST("/api/extensions/{extension_id}/enable", {
      params: { path: { extension_id: extensionId } },
      body: data,
    }),

  assign: (data: AssignExtensionRequest): Promise<ProjectExtensionAssignment> =>
    apiClient.POST("/api/extensions/assign", { body: data }),

  updateAssignmentVersion: (
    data: UpdateExtensionAssignmentVersionRequest,
  ): Promise<UpdateExtensionAssignmentVersionResponse> =>
    apiClient.POST("/api/extensions/assign/version", { body: data }),

  unassign: (data: UnassignExtensionRequest): Promise<ProjectExtensionAssignment> =>
    apiClient.POST("/api/extensions/unassign", { body: data }),
};

// ============================================================================
// Templates API (public — no auth required)
// ============================================================================

export const templatesApi = {
  list: (): Promise<TemplateInfo[]> => apiClient.GET("/api/templates"),
};

// ============================================================================
// Channels API
// ============================================================================

export const channelsApi = {
  list: (projectId: string): Promise<ChannelInfo[]> =>
    apiClient.GET("/api/projects/{project_id}/channels", {
      params: { path: { project_id: projectId } },
    }),

  create: (projectId: string, data: CreateChannelRequest): Promise<ChannelInfo> =>
    apiClient.POST("/api/projects/{project_id}/channels", {
      params: { path: { project_id: projectId } },
      body: data,
    }),

  update: (projectId: string, channelId: string, data: UpdateChannelRequest): Promise<ChannelInfo> =>
    apiClient.PATCH("/api/projects/{project_id}/channels/{channel_id}", {
      params: { path: { project_id: projectId, channel_id: channelId } },
      body: data,
    }),

  delete: (projectId: string, channelId: string): Promise<void> =>
    apiClient.DELETE("/api/projects/{project_id}/channels/{channel_id}", {
      params: { path: { project_id: projectId, channel_id: channelId } },
    }),

  setKeeper: (projectId: string, channelId: string): Promise<ChannelInfo> =>
    apiClient.POST("/api/projects/{project_id}/channels/{channel_id}/set-keeper", {
      params: { path: { project_id: projectId, channel_id: channelId } },
    }),

  test: (projectId: string, data: TestChannelRequest): Promise<TestChannelResponse> =>
    apiClient.POST("/api/projects/{project_id}/channels/test", {
      params: { path: { project_id: projectId } },
      body: data,
    }),
};

// ============================================================================
// Scouts API
// ============================================================================

export const scoutsApi = {
  create: (projectId: string, data: CreateScoutRequest): Promise<ScoutInfo> =>
    apiClient.POST("/api/projects/{project_id}/scouts", {
      params: { path: { project_id: projectId } },
      body: data,
    }),

  update: (projectId: string, chatId: string, data: UpdateScoutRequest): Promise<ScoutInfo> =>
    apiClient.PATCH("/api/projects/{project_id}/scouts/{chat_id}", {
      params: { path: { project_id: projectId, chat_id: chatId } },
      body: data,
    }),

  delete: (projectId: string, chatId: string): Promise<void> =>
    apiClient.DELETE("/api/projects/{project_id}/scouts/{chat_id}", {
      params: { path: { project_id: projectId, chat_id: chatId } },
    }),
};

// ============================================================================
// Admin API
// ============================================================================

export const adminApi = {
  getAiModels: (): Promise<AIModelCatalogEntry[]> =>
    apiClient.GET("/api/admin/ai/models"),

  getAiProviders: (): Promise<AIProviderCatalogResponse> =>
    apiClient.GET("/api/admin/ai/providers"),

  updateAiProviders: (data: AIProviderCatalogUpdateRequest): Promise<AIProviderCatalogResponse> =>
    apiClient.PUT("/api/admin/ai/providers", { body: data }),

  setAiProviderSecret: (providerId: string, data: AIProviderSecretWriteRequest): Promise<AIProviderEntry> =>
    apiClient.PUT("/api/admin/ai/providers/{provider_id}/secret", {
      params: { path: { provider_id: providerId } },
      body: data,
    }),

  clearAiProviderSecret: (providerId: string): Promise<AIProviderEntry> =>
    apiClient.DELETE("/api/admin/ai/providers/{provider_id}/secret", {
      params: { path: { provider_id: providerId } },
    }),

  getAiSettings: (): Promise<PlatformAISettings> =>
    apiClient.GET("/api/admin/ai/settings"),

  updateAiSettings: (data: PlatformAISettings): Promise<PlatformAISettings> =>
    apiClient.PUT("/api/admin/ai/settings", { body: data }),

  listUsers: (): Promise<AuthorizedUser[]> =>
    apiClient.GET("/api/admin/users"),

  getSkillUserPolicy: (username: string): Promise<PlatformSkillUserPolicyInfo> =>
    apiClient.GET("/api/admin/skill-governance/users/{username}", {
      params: { path: { username } },
    }),

  updateSkillUserPolicy: (
    username: string,
    data: PlatformSkillUserPolicyUpdateRequest,
  ): Promise<PlatformSkillUserPolicyInfo> =>
    apiClient.PUT("/api/admin/skill-governance/users/{username}", {
      params: { path: { username } },
      body: data,
    }),

  addUser: (data: AddUserRequest): Promise<AddUserResponse> =>
    apiClient.POST("/api/admin/users", { body: data }),

  updateFeishuBinding: (
    username: string,
    data: UpdateUserFeishuBindingRequest,
  ): Promise<AuthorizedUser> =>
    apiClient.PATCH("/api/admin/users/{username}/feishu-binding", {
      params: { path: { username } },
      body: data,
    }),

  listInviteCodes: (): Promise<InviteCodeInfo[]> =>
    apiClient.GET("/api/admin/invite-codes"),

  listOrphanedProjects: (): Promise<OrphanedProjectInfo[]> =>
    apiClient.GET("/api/admin/platform/orphaned-projects"),

  archiveOrphanedProjects: (data: ArchiveOrphanedProjectsRequest): Promise<ArchiveOrphanedProjectsResponse> =>
    apiClient.POST("/api/admin/platform/orphaned-projects/archive", { body: data }),

  createInviteCode: (data: CreateInviteCodeRequest): Promise<InviteCodeInfo> =>
    apiClient.POST("/api/admin/invite-codes", { body: data }),

  resetPassword: (username: string, data: ResetPasswordRequest): Promise<{ message: string }> =>
    apiClient.POST("/api/admin/users/{username}/reset-password", {
      params: { path: { username } },
      body: data,
    }),

  reissueActivation: (username: string): Promise<ReissueActivationResponse> =>
    apiClient.POST("/api/admin/users/{username}/reissue-activation", {
      params: { path: { username } },
    }),

  updateUserStatus: (username: string, data: UpdateUserStatusRequest): Promise<UpdateUserStatusResponse> =>
    apiClient.PATCH("/api/admin/users/{username}/status", {
      params: { path: { username } },
      body: data,
    }),

  getQueenStatus: (): Promise<QueenMonitorStatus> =>
    apiClient.GET("/api/admin/platform/queen/status"),

  listQueenRuns: (limit = 10): Promise<AgentRunListItem[]> =>
    apiClient.GET("/api/admin/platform/queen/runs", {
      params: { query: { limit } },
    }),

  getQueenRun: (runId: string): Promise<AgentRunDetail> =>
    apiClient.GET("/api/admin/platform/queen/runs/{run_id}", {
      params: { path: { run_id: runId } },
    }),

  listPlatformChanges: (params?: {
    changeType?: string;
    agentId?: string;
    limit?: number;
    offset?: number;
    dateFrom?: string;
    dateTo?: string;
  }): Promise<ChangeRecordPage> => {
    return apiClient.GET("/api/admin/platform/changes", {
      params: {
        query: {
          change_type: params?.changeType,
          agent_id: params?.agentId,
          limit: params?.limit,
          offset: params?.offset,
          date_from: params?.dateFrom,
          date_to: params?.dateTo,
        },
      },
    });
  },
};

// ============================================================================
// Auth API
// ============================================================================

export const authApi = {
  login: (data: LoginRequest): Promise<{ message: string }> =>
    apiClient.POST("/api/auth/login", { body: data }),

  activate: (data: ActivateAccountRequest): Promise<ActivateAccountResponse> =>
    apiClient.POST("/api/auth/activate", { body: data }),

  activationStatus: (token: string): Promise<ActivationStatusResponse> =>
    apiClient.GET("/api/auth/activate/status", {
      params: { query: { token } },
    }),

  bindExistingAccount: (data: BindExistingAccountRequest): Promise<BindExistingAccountResponse> =>
    apiClient.POST("/api/auth/activate/bind-existing", { body: data }),

  me: (): Promise<CurrentUser> =>
    apiClient.GET("/api/auth/me"),

  logout: (): Promise<{ message: string }> =>
    apiClient.POST("/api/auth/logout"),

  changePassword: (data: ChangePasswordRequest): Promise<{ message: string }> =>
    apiClient.PATCH("/api/auth/password", { body: data }),
};

// ============================================================================
// Platform API
// ============================================================================

export const platformApi = {
  health: (): Promise<PlatformHealth> => apiClient.GET("/healthz"),
};
