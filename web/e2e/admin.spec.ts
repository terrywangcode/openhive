import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Admin page", () => {
  test("renders user table with users", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");

    // Heading should be visible
    await expect(page.getByRole("heading", { name: "Authorized Users" })).toBeVisible({ timeout: 5000 });

    // Table should contain user rows
    await expect(page.getByRole("cell", { name: "viewer", exact: true })).toBeVisible({ timeout: 5000 });
  });

  test("invite codes section is visible", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");

    await expect(page.getByRole("heading", { name: "Invite Codes" })).toBeVisible({ timeout: 5000 });
    await expect(page.getByRole("cell", { name: "INV-ABC123" })).toBeVisible({ timeout: 5000 });
  });
});
