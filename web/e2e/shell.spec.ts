import { expect, test } from "@playwright/test";
import { loginAs, mockApi } from "./helpers";

test.describe("Dashboard shell", () => {
  test("wraps authenticated routes with the shared shell and preserves sidebar collapse across navigation", async ({ page }) => {
    await page.setViewportSize({ width: 1600, height: 900 });
    await loginAs(page);
    await page.goto("/projects");

    const shell = page.getByTestId("dashboard-shell");
    const sidebar = page.getByTestId("sidebar-nav");
    const appbar = page.getByTestId("platform-appbar");

    await expect(shell).toBeVisible({ timeout: 10000 });
    await expect(appbar).toBeHidden({ timeout: 10000 });
    await expect(appbar.getByText("Personal")).toHaveCount(0);
    await expect(appbar.getByText("OpenHive Platform")).toHaveCount(0);
    await expect(sidebar).toHaveAttribute("data-sidebar-collapsed", "false");
    await expect(sidebar.getByText(/^admin$/).last()).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: "Collapse sidebar" }).click();
    await expect(sidebar).toHaveAttribute("data-sidebar-collapsed", "true");

    await page.getByRole("link", { name: "Monitoring" }).click();
    await page.waitForURL("**/usage", { timeout: 10000 });
    await expect(page.getByTestId("dashboard-shell")).toBeVisible({ timeout: 10000 });
    await expect(page.getByTestId("sidebar-nav")).toHaveAttribute("data-sidebar-collapsed", "true");
  });

  test("keeps login and activation routes outside the authenticated shell", async ({ page }) => {
    await mockApi(page, { authenticated: false });
    await page.goto("/login");
    await expect(page.getByTestId("dashboard-shell")).toHaveCount(0);

    await page.goto("/activate?token=valid-token");
    await expect(page.getByTestId("dashboard-shell")).toHaveCount(0);
  });

  test("keeps desktop sidebar labels visible on common laptop widths", async ({ page }) => {
    await page.setViewportSize({ width: 1180, height: 900 });
    await loginAs(page);
    await page.goto("/projects");

    const sidebar = page.getByTestId("sidebar-nav");
    await expect(sidebar).toBeVisible({ timeout: 10000 });
    await expect(sidebar.getByText("Projects").last()).toBeVisible({ timeout: 10000 });
    await expect(sidebar.getByText("Operate")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: "Collapse sidebar" })).toBeVisible({ timeout: 10000 });
  });
});
