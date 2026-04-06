import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Project detail page", () => {
  test("shows project name and agents", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Xiaomi Auto", level: 1 })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Agents" })).toBeVisible({ timeout: 10000 });
  });

  test("shows scouts table", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Scouts" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("cell", { name: "Customer Group A" })).toBeVisible({ timeout: 10000 });
  });

  test("renders chart and metrics", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: /Negative Trend/i })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Recent Changes" })).toBeVisible({ timeout: 10000 });
  });

  test("explains that Keeper pairing is different from platform invite codes", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByText(/different from the platform invite code used with GatewayBot/i)).toBeVisible({
      timeout: 10000,
    });
  });
});
