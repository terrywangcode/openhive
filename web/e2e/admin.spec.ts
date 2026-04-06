import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Admin page", () => {
  test("renders user table with users", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Authorized Users" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("cell", { name: "viewer", exact: true })).toBeVisible({ timeout: 10000 });
  });

  test("invite codes section is visible", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Invite Codes" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("cell", { name: "INV-ABC123" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/platform admission through GatewayBot/i)).toBeVisible({ timeout: 10000 });
  });

  test("shows user activation status in admin table", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("cell", { name: "Pending activation" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Pending users can receive a fresh activation link/i)).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByText(/New PM users should usually start as pending activation/i)).toBeVisible({
      timeout: 10000,
    });
  });
});
