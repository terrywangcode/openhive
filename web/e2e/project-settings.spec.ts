import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Project settings page", () => {
  test("clarifies that project channels are separate from GatewayBot", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001/settings");

    await expect(page.getByRole("heading", { name: "Project Settings" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/project-level bots/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/separate from the platform GatewayBot/i)).toBeVisible({ timeout: 10000 });
  });
});
