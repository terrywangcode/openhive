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
  AgentRunDetail,
  AgentRunListItem,
  AuthorizedUser,
  ChangePasswordRequest,
  ChangeRecord,
  ChannelInfo,
  ConversationSessionDetail,
  ConversationSessionListItem,
  CreateChannelRequest,
  CreateInviteCodeRequest,
  CreateProjectRequest,
  CreateScoutRequest,
  UpdateScoutRequest,
  CurrentUser,
  FeedbackRecord,
  InviteCodeInfo,
  KeeperPairingCodeInfo,
  LoginRequest,
  MetricsData,
  PlatformHealth,
  PostSessionMessageRequest,
  ProjectDetail,
  PromptTestRecord,
  ResetPasswordRequest,
  ProjectSummary,
  ScoutInfo,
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
    triggeredBy?: string,
    dateFrom?: string,
    dateTo?: string,
  ): Promise<ChangeRecord[]> => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (changeType) params.set("change_type", changeType);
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

  addUser: (data: AddUserRequest): Promise<AuthorizedUser> =>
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
