import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Admin page", () => {
  test("uses the full dashboard content width", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    const container = page.getByTestId("admin-page-container");
    await expect(container).toBeVisible({ timeout: 10000 });

    const box = await container.boundingBox();
    expect(box).not.toBeNull();
    expect(box?.width ?? 0).toBeGreaterThan(1100);
  });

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
    await expect(page.getByRole("button", { name: "Copy Command" }).first()).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/share with the user to send to GatewayBot/i)).toBeVisible({ timeout: 10000 });
  });

  test("generated invite code shows the exact GatewayBot command", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    await page.getByRole("button", { name: "Generate Code" }).click();

    await expect(page.getByText("Send This Exact Message")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("invite code INV-ABC123")).toBeVisible({ timeout: 10000 });
    await expect(
      page.getByText(/paste it into a private chat with GatewayBot in Feishu exactly as shown/i),
    ).toBeVisible({ timeout: 10000 });
    await expect(
      page.getByText(/Invite codes are for GatewayBot platform admission, not project pairing/i),
    ).toBeVisible({ timeout: 10000 });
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
    await expect(page.getByRole("button", { name: "Copy Link" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Send this link to the user so they can complete account setup/i)).toBeVisible({
      timeout: 10000,
    });
    const tooltipTrigger = page.getByRole("button", { name: "Feishu binding guidance" }).first();
    await expect(tooltipTrigger).toBeVisible({ timeout: 10000 });
    await tooltipTrigger.hover();
    await expect(page.getByText(/Use Feishu binding only as an admin override/i)).toBeVisible({
      timeout: 10000,
    });
  });
});
