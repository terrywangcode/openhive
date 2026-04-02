import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Projects list", () => {
  test("renders project cards with names", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Xiaomi Auto" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Test Project" })).toBeVisible({ timeout: 10000 });
  });

  test("project cards show status info", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByText("2 projects")).toBeVisible({ timeout: 10000 });
  });

  test("create project button is visible", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("button", { name: /New Project/i })).toBeVisible({ timeout: 10000 });
  });
});
