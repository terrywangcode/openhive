/**
 * E2E test helpers — API mock setup and login simulation.
 *
 * Uses Playwright's page.route() to intercept all /api/* calls and return
 * JSON fixtures. No real backend required.
 *
 * The Next.js proxy checks for a session_token cookie before serving
 * protected pages. We inject this cookie via browser context to bypass
 * the server-side redirect.
 */

import { Page } from "@playwright/test";
import type { E2eMocks } from "@/lib/e2e-mocks";
import {
  mockAdminUsers,
  mockAuditEntries,
  mockChanges,
  mockFeedback,
  mockInviteCodes,
  mockMetrics,
  mockProjectDetail,
  mockProjects,
  mockTemplates,
  mockUser,
} from "./fixtures";

/**
 * Set up all API route intercepts on the page.
 * Call this before navigating to any page that makes API calls.
 */
export async function mockApi(
  page: Page,
  options: { authenticated?: boolean } = {},
) {
  const { authenticated = true } = options;
  const mockPayload: E2eMocks = {
    authenticated,
    mockUser,
    mockProjects,
    mockProjectDetail,
    mockMetrics,
    mockChanges,
    mockFeedback,
    mockAdminUsers,
    mockInviteCodes,
    mockAuditEntries,
    mockTemplates,
  };

  await page.context().addInitScript(
    (payload: E2eMocks) => {
      window.__OPENHIVE_E2E_MOCKS__ = payload;
    },
    mockPayload,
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
      await fulfillJson(mockUser);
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

    if (path === "/api/projects" && method === "GET") {
      await fulfillJson(mockProjects);
      return;
    }

    if (path === "/api/projects" && method === "POST") {
      await fulfillJson(mockProjects[0], 201);
      return;
    }

    if (path === `/api/projects/${mockProjectDetail.project_id}`) {
      await fulfillJson(mockProjectDetail);
      return;
    }

    if (path.endsWith("/metrics")) {
      await fulfillJson(mockMetrics);
      return;
    }

    if (path.endsWith("/changes")) {
      await fulfillJson(mockChanges);
      return;
    }

    if (path.endsWith("/feedback")) {
      await fulfillJson(mockFeedback);
      return;
    }

    if (path.endsWith("/scouts")) {
      await fulfillJson(mockProjectDetail.scouts);
      return;
    }

    if (path.endsWith("/channels")) {
      await fulfillJson([]);
      return;
    }

    if (path.endsWith("/prompt-tests") || path.endsWith("/traces") || path.includes("/token-usage")) {
      await fulfillJson([]);
      return;
    }

    if (path === "/api/admin/users") {
      await fulfillJson(
        method === "GET"
          ? mockAdminUsers
          : {
              user: mockAdminUsers[0],
              activation_url: "http://127.0.0.1:3000/activate?token=mock-admin-activation",
            },
      );
      return;
    }

    if (path.match(/^\/api\/admin\/users\/[^/]+\/reissue-activation$/) && method === "POST") {
      await fulfillJson({
        user: mockAdminUsers[1],
        activation_url: "http://127.0.0.1:3000/activate?token=mock-admin-reissue",
      });
      return;
    }

    if (path === "/api/admin/invite-codes") {
      await fulfillJson(method === "GET" ? mockInviteCodes : mockInviteCodes[0]);
      return;
    }

    if (path === "/api/audit") {
      await fulfillJson(mockAuditEntries);
      return;
    }

    if (path === "/api/templates") {
      await fulfillJson(mockTemplates);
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
export async function loginAs(page: Page) {
  // Set cookie so Next.js proxy allows access to protected routes
  await page.context().addCookies([
    {
      name: "session_token",
      value: "mock-session-token",
      url: "http://127.0.0.1:3000",
    },
  ]);
  await mockApi(page, { authenticated: true });
}
