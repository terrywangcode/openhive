/**
 * E2E test helpers — API mock setup and login simulation.
 *
 * Uses Playwright's page.route() to intercept all /api/* calls and return
 * JSON fixtures. No real backend required.
 *
 * The Next.js middleware checks for a session_token cookie before serving
 * protected pages. We inject this cookie via browser context to bypass
 * the server-side redirect.
 */

import { Page } from "@playwright/test";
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

  // Auth endpoints
  await page.route("**/api/auth/me", (route) => {
    if (authenticated) {
      return route.fulfill({ status: 200, json: mockUser });
    }
    return route.fulfill({ status: 401, json: { detail: "Not authenticated" } });
  });

  await page.route("**/api/auth/login", async (route) => {
    const request = route.request();
    const body = request.postDataJSON();
    if (body?.username === "admin" && body?.password === "password") {
      return route.fulfill({
        status: 200,
        json: mockUser,
        headers: {
          "Set-Cookie": "session_token=mock-token; Path=/; HttpOnly",
        },
      });
    }
    return route.fulfill({
      status: 401,
      json: { detail: "Invalid username or password" },
    });
  });

  await page.route("**/api/auth/logout", (route) => {
    return route.fulfill({ status: 200, json: { ok: true } });
  });

  // Projects endpoints
  await page.route("**/api/projects", (route) => {
    if (route.request().method() === "GET") {
      return route.fulfill({ status: 200, json: mockProjects });
    }
    // POST — create project
    return route.fulfill({ status: 201, json: mockProjects[0] });
  });

  await page.route("**/api/projects/*/metrics*", (route) => {
    return route.fulfill({ status: 200, json: mockMetrics });
  });

  await page.route("**/api/projects/*/changes*", (route) => {
    return route.fulfill({ status: 200, json: mockChanges });
  });

  await page.route("**/api/projects/*/feedback*", (route) => {
    return route.fulfill({ status: 200, json: mockFeedback });
  });

  await page.route("**/api/projects/*/scouts", (route) => {
    return route.fulfill({
      status: 200,
      json: mockProjectDetail.scouts,
    });
  });

  await page.route("**/api/projects/*/channels", (route) => {
    return route.fulfill({ status: 200, json: [] });
  });

  await page.route("**/api/projects/*/prompt-tests*", (route) => {
    return route.fulfill({ status: 200, json: [] });
  });

  await page.route("**/api/projects/*/traces*", (route) => {
    return route.fulfill({ status: 200, json: [] });
  });

  await page.route("**/api/projects/*/token-usage*", (route) => {
    return route.fulfill({ status: 200, json: [] });
  });

  // Must be AFTER the more specific project sub-routes
  await page.route(/\/api\/projects\/[^/]+$/, (route) => {
    if (route.request().method() === "GET") {
      return route.fulfill({ status: 200, json: mockProjectDetail });
    }
    return route.fulfill({ status: 200, json: mockProjectDetail });
  });

  // Admin endpoints
  await page.route("**/api/admin/users*", (route) => {
    if (route.request().method() === "GET") {
      return route.fulfill({ status: 200, json: mockAdminUsers });
    }
    return route.fulfill({ status: 201, json: mockAdminUsers[0] });
  });

  await page.route("**/api/admin/invite-codes*", (route) => {
    if (route.request().method() === "GET") {
      return route.fulfill({ status: 200, json: mockInviteCodes });
    }
    return route.fulfill({ status: 201, json: mockInviteCodes[0] });
  });

  // Audit
  await page.route("**/api/audit*", (route) => {
    return route.fulfill({ status: 200, json: mockAuditEntries });
  });

  // Templates
  await page.route("**/api/templates*", (route) => {
    return route.fulfill({ status: 200, json: mockTemplates });
  });

  // Health
  await page.route("**/healthz", (route) => {
    return route.fulfill({
      status: 200,
      json: { status: "ok", db: "healthy", agents: { active: 2 } },
    });
  });
}

/**
 * Simulate a logged-in user by:
 * 1. Setting the session_token cookie (bypasses Next.js middleware redirect)
 * 2. Setting up all API mocks
 */
export async function loginAs(page: Page) {
  // Set cookie so Next.js middleware allows access to protected routes
  await page.context().addCookies([
    {
      name: "session_token",
      value: "mock-session-token",
      domain: "127.0.0.1",
      path: "/",
    },
  ]);
  await mockApi(page, { authenticated: true });
}
