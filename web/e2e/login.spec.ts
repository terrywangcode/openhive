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
        domain: "localhost",
        path: "/",
      },
    ]);

    // After redirect, /api/auth/me must return authenticated
    await page.route("**/api/auth/me", (route) => {
      return route.fulfill({
        status: 200,
        json: { uid: "user-001", username: "admin", role: "admin" },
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
      timeout: 3000,
    });
  });
});
