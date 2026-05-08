/**
 * Fixture-backed dashboard regression helpers — API mock setup and login simulation.
 *
 * Uses Playwright's page.route() to intercept all /api/* calls and return
 * JSON fixtures. No real backend is exercised here; this lane proves UI
 * rendering and interaction against the dashboard contract only.
 *
 * The Next.js proxy checks for a session_token cookie before serving
 * protected pages. We inject this cookie via browser context to bypass
 * the server-side redirect.
 */

import { Page } from "@playwright/test";
import {
  defaultMockDevTaskArtifactContents,
  defaultMockDevTaskArtifacts,
  defaultMockDevTaskRuntimeEvents,
  defaultMockDevTasks,
  type E2eMocks,
} from "@/lib/e2e-mocks";
import {
  mockAiModels,
  mockAiProviders,
  mockAdminUsers,
  mockAuditEntries,
  mockChannels,
  mockChanges,
  mockExtensionCatalog,
  mockEffectiveAgentAiSettings,
  mockMarketplaceSources,
  mockSignals,
  mockInviteCodes,
  mockInstalledExtensions,
  mockLocalChatRooms,
  mockMetrics,
  mockOrphanedProjects,
  mockPlatformAiSettings,
  mockPlatformExtensionEntitlements,
  mockPlatformExtensionGovernance,
  mockPlatformSkillUserPolicy,
  mockProjectDetail,
  mockProjectAiSettings,
  mockProjectOperationalActionSettings,
  mockProjectSkillPolicy,
  mockProjectAgentTokenUsage,
  mockProjectRuns,
  mockProjectSessions,
  mockProjectSessionTokenUsage,
  mockProjectTokenUsage,
  mockPromptReviewConfig,
  mockPromptTests,
  mockProjects,
  mockQueenRunDetail,
  mockQueenRuns,
  mockQueenStatus,
  mockTemplates,
  mockUser,
} from "./fixtures";

/**
 * Set up all API route intercepts on the page.
 * Call this before navigating to any page that makes API calls.
 */
export async function mockApi(
  page: Page,
  options: {
    authenticated?: boolean;
    overrides?: Partial<E2eMocks>;
  } = {},
) {
  const { authenticated = true, overrides } = options;
  const mockPayload: E2eMocks = {
    authenticated,
    mockUser,
    mockProjects,
    mockProjectDetail,
    mockInstalledSkillContents: overrides?.mockInstalledSkillContents ?? {},
    mockMetrics,
    mockChanges,
    mockSignals,
    mockProjectSessions,
    mockLocalChatRooms,
    mockProjectRuns,
    mockPromptReviewConfig: overrides?.mockPromptReviewConfig ?? mockPromptReviewConfig,
    mockPromptTests,
    mockDevTasks: overrides?.mockDevTasks ?? defaultMockDevTasks,
    mockDevTaskArtifacts: overrides?.mockDevTaskArtifacts ?? defaultMockDevTaskArtifacts,
    mockDevTaskArtifactContents:
      overrides?.mockDevTaskArtifactContents ?? defaultMockDevTaskArtifactContents,
    mockDevTaskRuntimeEvents: overrides?.mockDevTaskRuntimeEvents ?? defaultMockDevTaskRuntimeEvents,
    mockTokenUsage: overrides?.mockTokenUsage ?? mockProjectTokenUsage,
    mockAgentTokenUsage: overrides?.mockAgentTokenUsage ?? mockProjectAgentTokenUsage,
    mockSessionTokenUsage: mockProjectSessionTokenUsage,
    mockAdminUsers,
    mockInviteCodes,
    mockOrphanedProjects,
    mockAiModels,
    mockAiProviders,
    mockPlatformAiSettings,
    mockPlatformSkillUserPolicy: overrides?.mockPlatformSkillUserPolicy ?? mockPlatformSkillUserPolicy,
    mockProjectAiSettings,
    mockProjectOperationalActionSettings: overrides?.mockProjectOperationalActionSettings ?? mockProjectOperationalActionSettings,
    mockProjectSkillPolicy,
    mockEffectiveAgentAiSettings,
    mockPlatformExtensionEntitlements: overrides?.mockPlatformExtensionEntitlements ?? mockPlatformExtensionEntitlements,
    mockExtensionCatalog,
    mockInstalledExtensions,
    mockMarketplaceSources,
    mockQueenStatus,
    mockQueenRuns,
    mockQueenRunDetail,
    mockAuditEntries,
    mockTemplates,
    ...overrides,
    mockPlatformExtensionGovernance: overrides?.mockPlatformExtensionGovernance ?? mockPlatformExtensionGovernance,
    mockChannels: overrides?.mockChannels ?? mockChannels,
  };
  const serializedMockPayload = JSON.stringify(mockPayload);

  await page.context().addInitScript(
    (payload: string) => {
      window.__OPENHIVE_E2E_MOCKS__ = JSON.parse(payload) as E2eMocks;
    },
    serializedMockPayload,
  );

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname !== "/" && url.pathname.endsWith("/") ? url.pathname.slice(0, -1) : url.pathname;
    const method = request.method().toUpperCase();

    const fulfillJson = async (json: unknown, status = 200) => {
      await route.fulfill({
        status,
        contentType: "application/json",
        body: JSON.stringify(json),
      });
    };

    if (path === "/api/auth/me") {
      if (!authenticated) {
        await fulfillJson({ detail: "Not authenticated" }, 401);
        return;
      }
      await fulfillJson(mockPayload.mockUser);
      return;
    }

    if (path === "/api/auth/login" && method === "POST") {
      const body = request.postDataJSON() as { username?: string; password?: string } | null;
      if (body?.username === "admin" && body?.password === "password") {
        await fulfillJson({ message: "ok" });
        return;
      }
      await fulfillJson({ detail: "Invalid username or password" }, 401);
      return;
    }

    if (path === "/api/auth/activate" && method === "POST") {
      let body: { token?: string; username?: string } | null = null;
      try {
        body = request.postDataJSON() as { token?: string; username?: string } | null;
      } catch {
        const raw = request.postData();
        body = raw
          ? (JSON.parse(raw) as { token?: string; username?: string } | null)
          : null;
      }
      if (body?.token === "expired-token" || body?.token === "invalid-token") {
        await fulfillJson({ detail: "Activation link is invalid or has expired" }, 410);
        return;
      }
      await fulfillJson({
        message: "Account activated successfully",
        username: body?.username ?? "new-user",
      });
      return;
    }

    if (path === "/api/auth/activate/status" && method === "GET") {
      const token = url.searchParams.get("token");
      if (token === "expired-token" || token === "invalid-token") {
        await fulfillJson({
          status: "invalid_or_expired",
          message: "Activation link is invalid or has expired.",
          username: null,
        });
        return;
      }
      if (token === "used-token") {
        await fulfillJson({
          status: "already_activated",
          message: "This activation link has already been used.",
          username: "existing-user",
        });
        return;
      }
      await fulfillJson({
        status: "pending_activation",
        message: "Activation link is valid.",
        username: "new-user",
      });
      return;
    }

    if (path === "/api/auth/activate/bind-existing" && method === "POST") {
      let body: { token?: string; username?: string } | null = null;
      try {
        body = request.postDataJSON() as { token?: string; username?: string } | null;
      } catch {
        const raw = request.postData();
        body = raw
          ? (JSON.parse(raw) as { token?: string; username?: string } | null)
          : null;
      }
      if (body?.token === "expired-token" || body?.token === "invalid-token") {
        await fulfillJson({ detail: "Activation link is invalid or has expired" }, 410);
        return;
      }
      if (body?.username === "wrong-user") {
        await fulfillJson({ detail: "Invalid username or password" }, 401);
        return;
      }
      await fulfillJson({
        message: "Existing account bound successfully",
        username: body?.username ?? "existing-user",
      });
      return;
    }

    if (path === "/api/auth/logout" && method === "POST") {
      await fulfillJson({ message: "ok" });
      return;
    }

    if (path === "/api/projects/account-token-usage" && method === "GET") {
      await fulfillJson(mockPayload.mockTokenUsage);
      return;
    }

    if (path === "/api/projects/account-token-usage/projects" && method === "GET") {
      await fulfillJson(mockPayload.mockAgentTokenUsage);
      return;
    }

    if (path === "/api/projects" && method === "GET") {
      await fulfillJson(mockPayload.mockProjects);
      return;
    }

    if (path === "/api/projects" && method === "POST") {
      await fulfillJson(mockPayload.mockProjects[0] ?? mockProjects[0], 201);
      return;
    }

    if (path === `/api/projects/${mockPayload.mockProjectDetail.project_id}`) {
      await fulfillJson(mockPayload.mockProjectDetail);
      return;
    }

    if (path.match(/^\/api\/projects\/[^/]+\/operational-action-settings$/)) {
      await fulfillJson(mockPayload.mockProjectOperationalActionSettings);
      return;
    }

    if (path.endsWith("/metrics")) {
      await fulfillJson(mockPayload.mockMetrics);
      return;
    }

    if (path.endsWith("/changes")) {
      const projectId = path.startsWith("/api/projects/") ? path.split("/")[3] : null;
      let scopedChanges = mockPayload.mockChanges;
      if (path === "/api/admin/platform/changes") {
        scopedChanges = mockPayload.mockChanges.filter((change) => change.project_id == null);
      } else if (projectId) {
        scopedChanges = mockPayload.mockChanges.filter((change) => change.project_id === projectId);
      }
      const limit = Number(url.searchParams.get("limit") ?? "50");
      const offset = Number(url.searchParams.get("offset") ?? "0");
      await fulfillJson({
        items: scopedChanges.slice(offset, offset + limit),
        total_count: scopedChanges.length,
      });
      return;
    }

    if (path.endsWith("/signals")) {
      await fulfillJson(mockPayload.mockSignals);
      return;
    }

    if (path.endsWith("/scouts")) {
      await fulfillJson(mockPayload.mockProjectDetail.scouts);
      return;
    }

    if (path.endsWith("/channels")) {
      await fulfillJson(mockPayload.mockChannels);
      return;
    }

    if (path.match(/^\/api\/projects\/[^/]+\/runs$/) && method === "GET") {
      const projectId = path.split("/")[3] ?? "";
      const agentId = url.searchParams.get("agent_id");
      const status = url.searchParams.get("status");
      const limit = Number(url.searchParams.get("limit") ?? "50");
      const offset = Number(url.searchParams.get("offset") ?? "0");
      const filteredRuns = mockPayload.mockProjectRuns
        .filter((run) => run.project_id === projectId)
        .filter((run) => (agentId ? run.agent_id === agentId : true))
        .filter((run) => (status ? run.status === status : true));
      await fulfillJson({
        items: filteredRuns.slice(offset, offset + limit),
        total_count: filteredRuns.length,
      });
      return;
    }

    if (path.match(/^\/api\/projects\/[^/]+\/sessions$/) && method === "GET") {
      const projectId = path.split("/")[3] ?? "";
      const agentId = url.searchParams.get("agent_id");
      const source = url.searchParams.get("source");
      const limit = Number(url.searchParams.get("limit") ?? "50");
      const offset = Number(url.searchParams.get("offset") ?? "0");
      const filteredSessions = mockPayload.mockProjectSessions
        .filter((session) => session.project_id === projectId)
        .filter((session) => (agentId ? session.agent_id === agentId : true))
        .filter((session) => (source ? session.source === source : true));
      await fulfillJson(filteredSessions.slice(offset, offset + limit));
      return;
    }

    if (path.endsWith("/prompt-tests") && method === "GET") {
      const projectId = path.split("/")[3] ?? "";
      await fulfillJson(mockPayload.mockPromptTests.filter((test) => test.project_id === projectId));
      return;
    }

    if (path.match(/^\/api\/projects\/[^/]+\/prompt-tests\/[^/]+\/approve$/) && method === "POST") {
      const [, , , projectId, , testId] = path.split("/");
      const test = mockPayload.mockPromptTests.find((candidate) => candidate.project_id === projectId && candidate.test_id === testId);
      if (!test) {
        await fulfillJson({ detail: "Prompt test not found" }, 404);
        return;
      }
      test.status = "approved";
      await fulfillJson(test);
      return;
    }

    if (path.match(/^\/api\/projects\/[^/]+\/prompt-tests\/[^/]+\/reject$/) && method === "POST") {
      const [, , , projectId, , testId] = path.split("/");
      const test = mockPayload.mockPromptTests.find((candidate) => candidate.project_id === projectId && candidate.test_id === testId);
      if (!test) {
        await fulfillJson({ detail: "Prompt test not found" }, 404);
        return;
      }
      test.status = "rejected";
      await fulfillJson(test);
      return;
    }

    if (path.match(/^\/api\/projects\/[^/]+\/token-usage$/) && method === "GET") {
      await fulfillJson(mockPayload.mockTokenUsage);
      return;
    }

    if (path.match(/^\/api\/projects\/[^/]+\/token-usage\/agents$/) && method === "GET") {
      await fulfillJson(mockPayload.mockAgentTokenUsage);
      return;
    }

    if (path.match(/^\/api\/projects\/[^/]+\/token-usage\/sessions$/) && method === "GET") {
      await fulfillJson(mockPayload.mockSessionTokenUsage);
      return;
    }

    if (path.endsWith("/traces")) {
      await fulfillJson([]);
      return;
    }

    if (path.match(/^\/api\/admin\/skill-governance\/users\/[^/]+$/)) {
      const username = decodeURIComponent(path.split("/")[5] ?? mockPayload.mockPlatformSkillUserPolicy.operator_user_id);
      if (method === "PUT") {
        const body = request.postDataJSON() as { install_grants?: unknown } | null;
        await fulfillJson({
          ...mockPayload.mockPlatformSkillUserPolicy,
          operator_user_id: username,
          install_grants: body?.install_grants ?? mockPayload.mockPlatformSkillUserPolicy.install_grants,
        });
        return;
      }
      await fulfillJson({
        ...mockPayload.mockPlatformSkillUserPolicy,
        operator_user_id: username,
      });
      return;
    }

    if (path === "/api/admin/users") {
      await fulfillJson(
        method === "GET"
          ? mockPayload.mockAdminUsers
          : {
              user: mockPayload.mockAdminUsers[0],
              activation_url: "http://127.0.0.1:3000/activate?token=mock-admin-activation",
            },
      );
      return;
    }

    if (path.match(/^\/api\/admin\/users\/[^/]+\/reissue-activation$/) && method === "POST") {
      await fulfillJson({
        user: mockPayload.mockAdminUsers[1] ?? mockPayload.mockAdminUsers[0],
        activation_url: "http://127.0.0.1:3000/activate?token=mock-admin-reissue",
      });
      return;
    }

    if (path === "/api/admin/invite-codes") {
      await fulfillJson(
        method === "GET" ? mockPayload.mockInviteCodes : mockPayload.mockInviteCodes[0]
      );
      return;
    }

    if (path === "/api/admin/ai/models") {
      await fulfillJson(mockPayload.mockAiModels);
      return;
    }

    if (path === "/api/admin/ai/providers") {
      if (method === "GET") {
        await fulfillJson({ providers: mockPayload.mockAiProviders });
        return;
      }

      const body = request.postDataJSON() as { providers?: Array<{
        provider_id: string;
        enabled?: boolean;
        display_name: string;
        base_url_override?: string | null;
        models?: Array<{ model_id: string; enabled?: boolean; display_name?: string | null }>;
      }> } | null;
      if (body?.providers) {
        const now = new Date().toISOString();
        mockPayload.mockAiProviders = body.providers
          .map((providerUpdate) => {
            const currentProvider = mockPayload.mockAiProviders.find((provider) => provider.provider_id === providerUpdate.provider_id);
            return {
              provider_id: providerUpdate.provider_id,
              adapter_type: currentProvider?.adapter_type ?? providerUpdate.provider_id,
              enabled: providerUpdate.enabled ?? true,
              display_name: providerUpdate.display_name,
              base_url_override: providerUpdate.base_url_override ?? null,
              secret_binding_mode: currentProvider?.secret_binding_mode ?? "env",
              secret_binding_status: currentProvider?.secret_binding_status ?? "unknown",
              secret_masked_value: currentProvider?.secret_masked_value ?? null,
              secret_last_checked_at: currentProvider?.secret_last_checked_at ?? null,
              secret_last_rotated_at: currentProvider?.secret_last_rotated_at ?? null,
              secret_last_rotated_by: currentProvider?.secret_last_rotated_by ?? null,
              updated_at: now,
              updated_by: "admin",
              models: (providerUpdate.models ?? []).map((modelUpdate) => {
                const currentModel = currentProvider?.models?.find((model) => model.model_id === modelUpdate.model_id);
                return {
                  model_id: modelUpdate.model_id,
                  enabled: modelUpdate.enabled ?? true,
                  display_name: modelUpdate.display_name ?? currentModel?.display_name ?? null,
                  context_window: currentModel?.context_window ?? null,
                  max_output: currentModel?.max_output ?? null,
                  base_url: currentModel?.base_url ?? null,
                  updated_at: now,
                  updated_by: "admin",
                };
              }),
            };
          })
          .sort((left, right) => left.provider_id.localeCompare(right.provider_id));
      }
      await fulfillJson({ providers: mockPayload.mockAiProviders });
      return;
    }

    const providerSecretMatch = path.match(/^\/api\/admin\/ai\/providers\/([^/]+)\/secret$/);
    if (providerSecretMatch) {
      const providerId = decodeURIComponent(providerSecretMatch[1] ?? "");
      const providerIndex = mockPayload.mockAiProviders.findIndex((provider) => provider.provider_id === providerId);
      if (providerIndex === -1) {
        await fulfillJson({ detail: `Unknown provider: ${providerId}` }, 404);
        return;
      }

      const now = new Date().toISOString();
      const currentProvider = mockPayload.mockAiProviders[providerIndex];
      if (method === "PUT") {
        mockPayload.mockAiProviders[providerIndex] = {
          ...currentProvider,
          secret_binding_mode: "gateway_managed",
          secret_binding_status: "configured",
          secret_masked_value: "********",
          secret_last_checked_at: now,
          secret_last_rotated_at: now,
          secret_last_rotated_by: "admin",
        };
      } else if (method === "DELETE") {
        mockPayload.mockAiProviders[providerIndex] = {
          ...currentProvider,
          secret_binding_mode: currentProvider.provider_id === "ollama" ? "runtime" : "env",
          secret_binding_status: currentProvider.provider_id === "ollama" ? "configured" : "bound",
          secret_masked_value: null,
          secret_last_checked_at: now,
          secret_last_rotated_at: now,
          secret_last_rotated_by: "admin",
        };
      }

      await fulfillJson(mockPayload.mockAiProviders[providerIndex]);
      return;
    }

    if (path === "/api/admin/ai/settings") {
      await fulfillJson(mockPayload.mockPlatformAiSettings);
      return;
    }

    if (path === "/api/admin/platform/queen/status") {
      await fulfillJson(mockPayload.mockQueenStatus);
      return;
    }

    if (path === "/api/admin/platform/queen/runs") {
      await fulfillJson(mockPayload.mockQueenRuns);
      return;
    }

    if (path.match(/^\/api\/admin\/platform\/queen\/runs\/[^/]+$/)) {
      await fulfillJson(mockPayload.mockQueenRunDetail);
      return;
    }

    if (path === "/api/audit") {
      await fulfillJson(mockPayload.mockAuditEntries);
      return;
    }

    if (path === "/api/templates") {
      await fulfillJson(mockPayload.mockTemplates);
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify({ detail: `Unhandled mock path: ${path}` }),
    });
  });
}

/**
 * Simulate a logged-in user by:
 * 1. Setting the session_token cookie (bypasses Next.js proxy redirect)
 * 2. Setting up all API mocks
 */
export async function loginAs(
  page: Page,
  options: {
    authenticated?: boolean;
    overrides?: Partial<E2eMocks>;
  } = {},
) {
  // Set cookie so Next.js proxy allows access to protected routes
  await page.context().addCookies([
    {
      name: "session_token",
      value: "mock-session-token",
      url: "http://127.0.0.1:3000",
    },
  ]);
  await mockApi(page, { authenticated: true, ...options });
}
