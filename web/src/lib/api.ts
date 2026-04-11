/**
 * Gateway API client for OpenHive Dashboard.
 *
 * Provides type-safe access to all backend endpoints with unified
 * error handling and cookie-based authentication.
 *
 * All components must use these functions — no raw fetch() in components.
 */

import type {
  AddUserRequest,
  AddUserResponse,
  ActivateAccountRequest,
  ActivateAccountResponse,
  AssignExtensionRequest,
  ActivationStatusResponse,
  AgentRunDetail,
  AgentRunListItem,
  AuthorizedUser,
  ChangePasswordRequest,
  ChangeRecord,
  ChannelInfo,
  ConversationSessionDetail,
  ConversationSessionListItem,
  CreateLocalChatRoomRequest,
  BindExistingAccountRequest,
  BindExistingAccountResponse,
  CreateChannelRequest,
  CreateInviteCodeRequest,
  CreateProjectRequest,
  CreateScoutRequest,
  ExtensionCatalogRecord,
  InstallExtensionRequest,
  InstallExtensionResponse,
  ListExtensionCatalogResponse,
  ListInstalledExtensionsResponse,
  ListMarketplaceSourcesResponse,
  UpdateScoutRequest,
  CurrentUser,
  FeedbackRecord,
  InviteCodeInfo,
  KeeperPairingCodeInfo,
  LocalChatRoomDetail,
  LocalChatRoomSummary,
  LoginRequest,
  MetricsData,
  PlatformHealth,
  PostLocalChatRoomMessageRequest,
  PostSessionMessageRequest,
  ProjectExtensionAssignment,
  ProjectDetail,
  PromptTestRecord,
  ResetPasswordRequest,
  ReissueActivationResponse,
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
  UpdateUserFeishuBindingRequest,
  UpdateChannelRequest,
} from "@/types/api";
import {
  getE2eMocks,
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

// Use relative URL in browser (proxied by Next.js rewrites → :8080)
// Can be overridden via NEXT_PUBLIC_API_URL for server-side or custom deployments
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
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
    const text = await response.text().catch(() => response.statusText);
    throw new ApiError(response.status, text);
  }

  return response.json() as Promise<T>;
}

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

  if (path === "/api/projects") {
    return (method === "GET" ? mocks.mockProjects : mocks.mockProjects[0]) as T;
  }

  if (path === `/api/projects/${mocks.mockProjectDetail.project_id}`) {
    return mocks.mockProjectDetail as T;
  }

  if (path.endsWith("/metrics")) {
    return mocks.mockMetrics as T;
  }

  if (path.endsWith("/changes")) {
    return mocks.mockChanges as T;
  }

  if (path.endsWith("/feedback")) {
    return mocks.mockFeedback as T;
  }

  if (path.endsWith("/scouts")) {
    return mocks.mockProjectDetail.scouts as T;
  }

  if (path.endsWith("/channels")) {
    return mocks.mockChannels as T;
  }

  if (path.endsWith("/prompt-tests")) {
    return [] as T;
  }

  if (path.endsWith("/traces")) {
    return [] as T;
  }

  if (path.includes("/token-usage")) {
    return [] as T;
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

  if (path === "/api/admin/invite-codes") {
    return (method === "GET" ? mocks.mockInviteCodes : mocks.mockInviteCodes[0]) as T;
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

  if (path === "/api/admin/platform/changes") {
    return mocks.mockChanges.filter((change) => change.project_id == null) as T;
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

  if (path === "/api/extensions/installed") {
    return { items: mocks.mockInstalledExtensions } as T;
  }

  if (path === "/api/extensions/sources") {
    return { items: mocks.mockMarketplaceSources } as T;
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
    return {
      project_id: body?.project_id ?? "proj-001",
      extension_id: body?.extension_id ?? "plugin.alpha",
      version: body?.version ?? "1.0.0",
      assignment_type: body?.assignment_type ?? "project",
      agent_id: body?.agent_id ?? null,
      enabled: true,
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
  list: (): Promise<ProjectSummary[]> =>
    request("/api/projects"),

  create: (data: CreateProjectRequest): Promise<ProjectSummary> =>
    request("/api/projects", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  get: (id: string): Promise<ProjectDetail> =>
    request(`/api/projects/${id}`),

  getMetrics: (id: string, metricName = "negative_count", days = 7): Promise<MetricsData> =>
    request(`/api/projects/${id}/metrics?metric_name=${metricName}&days=${days}`),

  getChanges: (
    id: string,
    limit = 50,
    offset = 0,
    changeType?: string,
    agentId?: string,
    triggeredBy?: string,
    dateFrom?: string,
    dateTo?: string,
  ): Promise<ChangeRecord[]> => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (changeType) params.set("change_type", changeType);
    if (agentId) params.set("agent_id", agentId);
    if (triggeredBy) params.set("triggered_by", triggeredBy);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    return request(`/api/projects/${id}/changes?${params.toString()}`);
  },

  getFeedback: (id: string, status?: string, limit = 50): Promise<FeedbackRecord[]> => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (status) params.set("status", status);
    return request(`/api/projects/${id}/feedback?${params.toString()}`);
  },

  listPromptTests: (id: string, limit = 20): Promise<PromptTestRecord[]> =>
    request(`/api/projects/${id}/prompt-tests?limit=${limit}`),

  listSessions: (
    id: string,
    params?: { agentId?: string; source?: string; limit?: number },
  ): Promise<ConversationSessionListItem[]> => {
    const search = new URLSearchParams();
    if (params?.agentId) search.set("agent_id", params.agentId);
    if (params?.source) search.set("source", params.source);
    if (params?.limit) search.set("limit", String(params.limit));
    const qs = search.toString();
    return request(`/api/projects/${id}/sessions${qs ? `?${qs}` : ""}`);
  },

  getSession: (id: string, sessionId: string): Promise<ConversationSessionDetail> =>
    request(`/api/projects/${id}/sessions/${sessionId}`),

  listRuns: (
    id: string,
    params?: { agentId?: string; status?: string; limit?: number },
  ): Promise<AgentRunListItem[]> => {
    const search = new URLSearchParams();
    if (params?.agentId) search.set("agent_id", params.agentId);
    if (params?.status) search.set("status", params.status);
    if (params?.limit) search.set("limit", String(params.limit));
    const qs = search.toString();
    return request(`/api/projects/${id}/runs${qs ? `?${qs}` : ""}`);
  },

  getRun: (id: string, runId: string): Promise<AgentRunDetail> =>
    request(`/api/projects/${id}/runs/${runId}`),

  createKeeperPairingCode: (id: string): Promise<KeeperPairingCodeInfo> =>
    request(`/api/projects/${id}/keeper-pairing-code`, {
      method: "POST",
    }),

  createKeeperSession: (
    id: string,
    data: PostSessionMessageRequest,
  ): Promise<ConversationSessionDetail> =>
    request(`/api/projects/${id}/keeper-sessions`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  postSessionMessage: (
    id: string,
    sessionId: string,
    data: PostSessionMessageRequest,
  ): Promise<ConversationSessionDetail> =>
    request(`/api/projects/${id}/sessions/${sessionId}/messages`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  createLocalChatRoom: (
    id: string,
    data: CreateLocalChatRoomRequest,
  ): Promise<LocalChatRoomDetail> =>
    request(`/api/projects/${id}/local-chat/rooms`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  listLocalChatRooms: (id: string): Promise<LocalChatRoomSummary[]> =>
    request(`/api/projects/${id}/local-chat/rooms`),

  getLocalChatRoom: (
    id: string,
    roomId: string,
  ): Promise<LocalChatRoomDetail> =>
    request(`/api/projects/${id}/local-chat/rooms/${roomId}`),

  postLocalChatRoomMessage: (
    id: string,
    roomId: string,
    data: PostLocalChatRoomMessageRequest,
  ): Promise<LocalChatRoomDetail> =>
    request(`/api/projects/${id}/local-chat/rooms/${roomId}/messages`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getTokenUsage: (id: string, days = 7, agentId?: string): Promise<TokenUsageDayRow[]> => {
    const params = new URLSearchParams({ days: String(days) });
    if (agentId) params.set("agent_id", agentId);
    return request(`/api/projects/${id}/token-usage?${params.toString()}`);
  },

  getAgentTokenUsage: (id: string, days = 7): Promise<TokenUsageScopeRow[]> =>
    request(`/api/projects/${id}/token-usage/agents?days=${days}`),

  getSessionTokenUsage: (id: string, days = 7): Promise<TokenUsageScopeRow[]> =>
    request(`/api/projects/${id}/token-usage/sessions?days=${days}`),

  getAccountTokenUsage: (days = 7): Promise<TokenUsageDayRow[]> =>
    request(`/api/projects/account-token-usage?days=${days}`),

  getAccountProjectTokenUsage: (days = 7): Promise<TokenUsageScopeRow[]> =>
    request(`/api/projects/account-token-usage/projects?days=${days}`),

  listTraces: (id: string, days = 7, limit = 50): Promise<TraceListItem[]> =>
    request(`/api/projects/${id}/traces?days=${days}&limit=${limit}`),

  getTrace: (id: string, traceId: string): Promise<TraceDetail> =>
    request(`/api/projects/${id}/traces/${traceId}`),

  approvePromptTest: (id: string, testId: string): Promise<PromptTestRecord> =>
    request(`/api/projects/${id}/prompt-tests/${testId}/approve`, { method: "POST" }),

  rejectPromptTest: (id: string, testId: string): Promise<PromptTestRecord> =>
    request(`/api/projects/${id}/prompt-tests/${testId}/reject`, { method: "POST" }),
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
    const search = new URLSearchParams();
    if (params?.type) search.set("type", params.type);
    if (params?.sourceType) search.set("source_type", params.sourceType);
    if (params?.trustTier) search.set("trust_tier", params.trustTier);
    if (params?.installed !== undefined) search.set("installed", String(params.installed));
    if (params?.enabled !== undefined) search.set("enabled", String(params.enabled));
    if (params?.q) search.set("q", params.q);
    if (params?.channelProvider) search.set("channel_provider", params.channelProvider);
    const qs = search.toString();
    return request(`/api/extensions/catalog${qs ? `?${qs}` : ""}`);
  },

  listInstalled: (): Promise<ListInstalledExtensionsResponse> =>
    request("/api/extensions/installed"),

  listSources: (): Promise<ListMarketplaceSourcesResponse> =>
    request("/api/extensions/sources"),

  install: (data: InstallExtensionRequest): Promise<InstallExtensionResponse> =>
    request("/api/extensions/install", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  setEnabled: (
    extensionId: string,
    data: SetExtensionEnabledRequest,
  ): Promise<SetExtensionEnabledResponse> =>
    request(`/api/extensions/${encodeURIComponent(extensionId)}/enable`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  assign: (data: AssignExtensionRequest): Promise<ProjectExtensionAssignment> =>
    request("/api/extensions/assign", {
      method: "POST",
      body: JSON.stringify(data),
    }),
};

// ============================================================================
// Templates API (public — no auth required)
// ============================================================================

export const templatesApi = {
  list: (): Promise<TemplateInfo[]> => request("/api/templates"),
};

// ============================================================================
// Channels API
// ============================================================================

export const channelsApi = {
  list: (projectId: string): Promise<ChannelInfo[]> =>
    request(`/api/projects/${projectId}/channels`),

  create: (projectId: string, data: CreateChannelRequest): Promise<ChannelInfo> =>
    request(`/api/projects/${projectId}/channels`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  update: (projectId: string, channelId: string, data: UpdateChannelRequest): Promise<ChannelInfo> =>
    request(`/api/projects/${projectId}/channels/${channelId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  delete: (projectId: string, channelId: string): Promise<void> =>
    request(`/api/projects/${projectId}/channels/${channelId}`, { method: "DELETE" }),

  setKeeper: (projectId: string, channelId: string): Promise<ChannelInfo> =>
    request(`/api/projects/${projectId}/channels/${channelId}/set-keeper`, { method: "POST" }),

  test: (projectId: string, data: TestChannelRequest): Promise<TestChannelResponse> =>
    request(`/api/projects/${projectId}/channels/test`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
};

// ============================================================================
// Scouts API
// ============================================================================

export const scoutsApi = {
  create: (projectId: string, data: CreateScoutRequest): Promise<ScoutInfo> =>
    request(`/api/projects/${projectId}/scouts`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  update: (projectId: string, chatId: string, data: UpdateScoutRequest): Promise<ScoutInfo> =>
    request(`/api/projects/${projectId}/scouts/${encodeURIComponent(chatId)}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  delete: (projectId: string, chatId: string): Promise<void> =>
    request(`/api/projects/${projectId}/scouts/${encodeURIComponent(chatId)}`, {
      method: "DELETE",
    }),
};

// ============================================================================
// Admin API
// ============================================================================

export const adminApi = {
  listUsers: (): Promise<AuthorizedUser[]> =>
    request("/api/admin/users"),

  addUser: (data: AddUserRequest): Promise<AddUserResponse> =>
    request("/api/admin/users", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  updateFeishuBinding: (
    username: string,
    data: UpdateUserFeishuBindingRequest,
  ): Promise<AuthorizedUser> =>
    request(`/api/admin/users/${encodeURIComponent(username)}/feishu-binding`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  listInviteCodes: (): Promise<InviteCodeInfo[]> =>
    request("/api/admin/invite-codes"),

  createInviteCode: (data: CreateInviteCodeRequest): Promise<InviteCodeInfo> =>
    request("/api/admin/invite-codes", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  resetPassword: (username: string, data: ResetPasswordRequest): Promise<{ message: string }> =>
    request(`/api/admin/users/${encodeURIComponent(username)}/reset-password`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  reissueActivation: (username: string): Promise<ReissueActivationResponse> =>
    request(`/api/admin/users/${encodeURIComponent(username)}/reissue-activation`, {
      method: "POST",
    }),

  getQueenStatus: (): Promise<QueenMonitorStatus> =>
    request("/api/admin/platform/queen/status"),

  listQueenRuns: (limit = 10): Promise<AgentRunListItem[]> =>
    request(`/api/admin/platform/queen/runs?limit=${limit}`),

  getQueenRun: (runId: string): Promise<AgentRunDetail> =>
    request(`/api/admin/platform/queen/runs/${encodeURIComponent(runId)}`),

  listPlatformChanges: (params?: {
    changeType?: string;
    agentId?: string;
    limit?: number;
    offset?: number;
    dateFrom?: string;
    dateTo?: string;
  }): Promise<ChangeRecord[]> => {
    const search = new URLSearchParams();
    if (params?.changeType) search.set("change_type", params.changeType);
    if (params?.agentId) search.set("agent_id", params.agentId);
    if (params?.limit) search.set("limit", String(params.limit));
    if (params?.offset) search.set("offset", String(params.offset));
    if (params?.dateFrom) search.set("date_from", params.dateFrom);
    if (params?.dateTo) search.set("date_to", params.dateTo);
    const qs = search.toString();
    return request(`/api/admin/platform/changes${qs ? `?${qs}` : ""}`);
  },
};

// ============================================================================
// Auth API
// ============================================================================

export const authApi = {
  login: (data: LoginRequest): Promise<{ message: string }> =>
    request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  activate: (data: ActivateAccountRequest): Promise<ActivateAccountResponse> =>
    request("/api/auth/activate", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  activationStatus: (token: string): Promise<ActivationStatusResponse> =>
    request(`/api/auth/activate/status?token=${encodeURIComponent(token)}`),

  bindExistingAccount: (data: BindExistingAccountRequest): Promise<BindExistingAccountResponse> =>
    request("/api/auth/activate/bind-existing", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  me: (): Promise<CurrentUser> =>
    request("/api/auth/me"),

  logout: (): Promise<{ message: string }> =>
    request("/api/auth/logout", { method: "POST" }),

  changePassword: (data: ChangePasswordRequest): Promise<{ message: string }> =>
    request("/api/auth/password", {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
};

// ============================================================================
// Platform API
// ============================================================================

export const platformApi = {
  health: (): Promise<PlatformHealth> => request("/healthz"),
};
