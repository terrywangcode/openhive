/**
 * Dashboard API types — manually synced with packages/shared/api_types.py.
 *
 * When the backend types change, update packages/shared/api_types.ts
 * and this file in the same PR (API contract is sacred).
 */

// ============================================================================
// Project Types
// ============================================================================

export interface AgentStatus {
  agent_id: string;
  agent_type: "keeper" | "scout" | "forager";
  status: "active" | "idle" | "error" | "stopped";
  last_active: string | null;
  error_message: string | null;
}

export interface ProjectSummary {
  project_id: string;
  project_name: string;
  status: "active" | "paused" | "archived";
  pm_user_id: string;
  keeper_status: "active" | "idle" | "error" | "stopped";
  scout_count: number;
  forager_status: "running" | "stopped" | "error" | null;
  today_negative_count: number;
  pending_feedback_count: number;
  created_at: string;
}

export interface ScoutInfo {
  agent_id: string;
  group_id: string;
  group_name: string;
  group_type: "internal" | "client";
  status: "active" | "idle" | "error";
  installed_skills: string[];
  channel_id: string | null;
  role_description: string | null;
  created_at: string;
}

export interface UpdateScoutRequest {
  chat_id?: string;
  group_name?: string;
  group_type?: "internal" | "client";
  role_description?: string;
  channel_id?: string;
}

export interface ConversationSessionListItem {
  session_id: string;
  project_id: string;
  agent_id: string;
  agent_role: string;
  source: "feishu_private" | "feishu_group" | "web";
  counterparty_id: string | null;
  counterparty_name: string | null;
  group_id: string | null;
  status: string;
  message_count: number;
  started_at: string;
  last_message_at: string;
  last_trace_id: string | null;
}

export interface ConversationMessageItem {
  message_id: string;
  session_id: string;
  project_id: string;
  agent_id: string;
  run_id: string | null;
  trace_id: string | null;
  role: string;
  sender_id: string | null;
  sender_name: string | null;
  content_text: string;
  content_json: Record<string, unknown>;
  message_source_id: string | null;
  created_at: string;
}

export interface ConversationSessionDetail extends ConversationSessionListItem {
  messages: ConversationMessageItem[];
}

export interface PostSessionMessageRequest {
  content_text: string;
}

export interface ProjectDetail {
  project_id: string;
  project_name: string;
  status: "active" | "paused" | "archived";
  pm_user_id: string;
  created_at: string;
  agents: AgentStatus[];
  scouts: ScoutInfo[];
  recent_changes: ChangeRecord[];
}

// ============================================================================
// Metrics Types
// ============================================================================

export interface MetricsDataPoint {
  date: string;
  value: number;
}

export interface MetricsData {
  metric_name: string;
  data_points: MetricsDataPoint[];
  total: number;
}

// ============================================================================
// Change / Audit Types
// ============================================================================

export interface ChangeRecord {
  change_id: string;
  project_id: string;
  change_type: "config_update" | "skill_install" | "forager_deploy" | "manual";
  description: string;
  triggered_by: "keeper" | "pm" | "system";
  status: "pending" | "approved" | "rejected" | "applied";
  diff_content: string | null;
  created_at: string;
  applied_at: string | null;
}

// ============================================================================
// Feedback Types
// ============================================================================

export interface FeedbackRecord {
  feedback_id: string;
  project_id: string;
  group_id: string;
  raw_content: string;
  feedback_type: string;
  severity: "low" | "medium" | "high";
  status: "pending" | "processed" | "ignored";
  created_at: string;
  processed_at: string | null;
}

// ============================================================================
// Prompt Shadow Testing Types
// ============================================================================

export interface PromptTestRecord {
  test_id: string;
  project_id: string;
  forager_id: string;
  run_at: string;
  production_prompt: string | null;
  shadow_prompt: string;
  input_sample: unknown[];
  production_output: unknown[];
  shadow_output: unknown[];
  diff_count: number;
  total_count: number;
  status: 'pending' | 'approved' | 'rejected';
  created_at: string;
}

// ============================================================================
// Admin Types
// ============================================================================

export interface AuthorizedUser {
  username: string;
  name: string | null;
  role: "pm" | "admin";
  feishu_user_id: string | null;
  invited_by: string | null;
  created_at: string;
}

export interface InviteCodeInfo {
  code: string;
  created_by: string;
  used_by: string | null;
  used_at: string | null;
  expires_at: string;
  status: "active" | "used" | "expired";
}

export interface AddUserRequest {
  username: string;
  password: string;
  role: "pm" | "admin";
}

export interface UpdateUserFeishuBindingRequest {
  feishu_user_id: string | null;
}

export interface KeeperPairingCodeInfo {
  code: string;
  project_id: string;
  expires_at: string;
  status: "active" | "used" | "expired";
}

export interface CreateInviteCodeRequest {
  expires_in_hours: number;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

export interface TemplateInfo {
  key: string;
  name: string;
  description: string;
}

export interface CreateProjectRequest {
  project_name: string;
  keywords: string[];
  template_name?: string | null;
}

export interface ChannelInfo {
  channel_id: string;
  feishu_app_id: string;
  label: string | null;
  is_keeper: boolean;
}

export interface CreateChannelRequest {
  feishu_app_id: string;
  app_secret: string;
  label?: string;
}

export interface UpdateChannelRequest {
  feishu_app_id?: string;
  app_secret?: string;
  label?: string;
}

export interface TestChannelRequest {
  app_id: string;
  app_secret: string;
}

export interface TestChannelResponse {
  valid: boolean;
  message: string;
}

export interface CreateScoutRequest {
  chat_id: string;
  group_name: string;
  group_type: "internal" | "client";
  role_description: string;
  channel_id: string;
}

// ============================================================================
// Auth Types
// ============================================================================

export interface CurrentUser {
  username: string;
  role: "pm" | "admin";
  projects: string[];
}

// ============================================================================
// Trace / Span Types
// ============================================================================

export interface SpanDetail {
  span_id: string;
  parent_span_id: string | null;
  operation: string;
  status: string;
  start_time: string;
  duration_ms: number;
  attributes: Record<string, unknown>;
}

export interface TraceListItem {
  trace_id: string;
  agent_id: string;
  operation: string;
  status: string;
  duration_ms: number;
  created_at: string;
}

export interface TraceDetail {
  trace_id: string;
  project_id: string;
  spans: SpanDetail[];
}

export interface TokenUsageDayRow {
  date: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
}

export interface TokenUsageScopeRow {
  scope_id: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  request_count: number;
  error_count: number;
  estimated_cost_usd: number | null;
}

export interface AgentRunListItem {
  run_id: string;
  trace_id: string | null;
  project_id: string;
  agent_id: string;
  role: string;
  invocation_source: string;
  sender_name: string | null;
  status: string;
  llm_calls: number;
  tool_calls: number;
  total_input_tokens: number;
  total_output_tokens: number;
  duration_ms: number | null;
  started_at: string;
  finished_at: string | null;
}

export interface AgentRunEventItem {
  sequence_no: number;
  category: string;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface AgentRunDetail extends AgentRunListItem {
  error_message: string | null;
  events: AgentRunEventItem[];
  spans: SpanDetail[];
}

// ============================================================================
// Platform / Health Types
// ============================================================================

export interface ResetPasswordRequest {
  new_password: string;
}

export interface PlatformHealth {
  status: "ok" | "degraded";
  db: "healthy" | "unreachable";
  agents: { active: number };
}
