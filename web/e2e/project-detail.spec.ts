import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Project detail page", () => {
  test("shows project name and agents", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");

    // Project name in the h1 heading
    await expect(page.getByRole("heading", { name: "Xiaomi Auto", level: 1 })).toBeVisible({ timeout: 5000 });

    // Agents section heading
    await expect(page.getByRole("heading", { name: "Agents" })).toBeVisible({ timeout: 5000 });
  });

  test("shows scouts table", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");

    // Scouts section heading
    await expect(page.getByRole("heading", { name: "Scouts" })).toBeVisible({ timeout: 5000 });

    // Scout group name in the table
    await expect(page.getByRole("cell", { name: "Customer Group A" })).toBeVisible({ timeout: 5000 });
  });

  test("renders chart and metrics", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");

    // Negative Trend chart heading
    await expect(page.getByRole("heading", { name: /Negative Trend/i })).toBeVisible({ timeout: 5000 });

    // Recent Changes section
    await expect(page.getByRole("heading", { name: "Recent Changes" })).toBeVisible({ timeout: 5000 });
  });
});
