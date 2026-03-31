import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Projects list", () => {
  test("renders project cards with names", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");

    // Wait for projects to load — check the heading within project cards
    await expect(page.getByRole("heading", { name: "Xiaomi Auto" })).toBeVisible({ timeout: 5000 });
    await expect(page.getByRole("heading", { name: "Test Project" })).toBeVisible({ timeout: 5000 });
  });

  test("project cards show status info", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");

    // Project count indicator
    await expect(page.getByText("2 projects")).toBeVisible({ timeout: 5000 });
  });

  test("create project button is visible", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");

    // The button text is "+ New Project"
    await expect(page.getByRole("button", { name: /New Project/i })).toBeVisible({ timeout: 5000 });
  });
});
