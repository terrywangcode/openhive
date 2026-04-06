import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";

test.describe("Login page", () => {
  test("/login responds successfully for unauthenticated users", async ({
    page,
  }) => {
    await mockApi(page, { authenticated: false });
    const response = await page.goto("/login");

    expect(response).not.toBeNull();
    expect(response?.status()).toBe(200);
    expect(page.url()).toContain("/login");
  });

  test("shows login form", async ({ page }) => {
    await mockApi(page, { authenticated: false });
    await page.goto("/login");

    await expect(page.getByRole("heading", { name: "OpenHive" })).toBeVisible();
    await expect(page.getByLabel("Username")).toBeVisible();
    await expect(page.getByLabel("Password")).toBeVisible();
    await expect(page.getByRole("button", { name: "Login" })).toBeVisible();
    await expect(page.getByText(/Redeemed an invite code in GatewayBot/i)).toBeVisible();
  });

  test("login with valid credentials redirects to /projects", async ({ page }) => {
    await mockApi(page, { authenticated: false });
    await page.goto("/login");

    await page.getByLabel("Username").fill("admin");
    await page.getByLabel("Password").fill("password");

    // Pre-set the cookie so the hard redirect to /projects passes proxy
    await page.context().addCookies([
      {
        name: "session_token",
        value: "mock-session-token",
        url: "http://127.0.0.1:3000",
      },
    ]);

    // After redirect, /api/auth/me must return authenticated
    await page.route("**/api/auth/me", (route) => {
      return route.fulfill({
        status: 200,
        json: { username: "admin", role: "admin", projects: ["proj-001", "proj-002"] },
      });
    });

    await page.getByRole("button", { name: "Login" }).click();

    await page.waitForURL("**/projects", { timeout: 5000 });
    expect(page.url()).toContain("/projects");
  });

  test("login with invalid credentials shows error", async ({ page }) => {
    await mockApi(page, { authenticated: false });
    await page.goto("/login");

    await page.getByLabel("Username").fill("admin");
    await page.getByLabel("Password").fill("wrong");
    await page.getByRole("button", { name: "Login" }).click();

    await expect(page.getByText("Invalid username or password")).toBeVisible({
      timeout: 10000,
    });
  });

  test("shows activation success hint when redirected from activation flow", async ({ page }) => {
    await mockApi(page, { authenticated: false });
    await page.goto("/login?activated=1");

    await expect(page.getByText("Account activated. Sign in with your new credentials.")).toBeVisible();
  });
});
