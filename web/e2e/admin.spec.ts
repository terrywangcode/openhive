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
    expect(box?.width ?? 0).toBeGreaterThan(900);
  });

  test("renders user table with users", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    const queenMonitorSection = page.locator("#queen-monitor");
    const platformAiSection = page.locator("#platform-ai-settings");
    const providerManagementSection = page.locator("#provider-management");
    const authorizedUsersSection = page.locator("#authorized-users");

    await expect(queenMonitorSection.getByRole("heading", { name: "Queen Monitor" })).toBeVisible({ timeout: 10000 });
    await expect(platformAiSection.getByRole("heading", { name: "Platform AI Settings" })).toBeVisible({ timeout: 10000 });
    await expect(providerManagementSection.getByRole("heading", { name: "Provider management" })).toBeVisible({ timeout: 10000 });
    await expect(platformAiSection.getByText(/shared AI profile catalog/i)).toBeVisible({ timeout: 10000 });
    await expect(platformAiSection.getByText(/Profiles: 3/i)).toBeVisible({ timeout: 10000 });
    await expect(queenMonitorSection.getByText(/Consecutive healthy/i)).toBeVisible({ timeout: 10000 });
    await expect(queenMonitorSection.getByText(/Missed runs in 24h/i)).toBeVisible({ timeout: 10000 });
    await expect(queenMonitorSection.getByText(/Recent heartbeat runs/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: "Manage AI settings" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: "Manage providers" })).toBeVisible({ timeout: 10000 });
    await expect(authorizedUsersSection.getByRole("heading", { name: "Activation and Feishu binding" })).toBeVisible({ timeout: 10000 });
    await expect(authorizedUsersSection.getByRole("cell", { name: "viewer", exact: true })).toBeVisible({ timeout: 10000 });
  });

  test("warns before disabling provider-backed entries used by active profiles", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    await page.getByRole("button", { name: "Manage providers" }).click();

    const qwenCard = page.getByTestId("provider-card-qwen");
    await expect(qwenCard).toBeVisible({ timeout: 10000 });
    await qwenCard.getByLabel("Qwen status").selectOption("disabled");

    await expect(
      qwenCard.getByText(/Qwen is still used by profiles (balanced, economy|economy, balanced)/i),
    ).toBeVisible({ timeout: 10000 });

    await qwenCard.getByLabel("qwen3-max status").selectOption("disabled");
    await expect(
      qwenCard.getByText(/Qwen3 Max is still referenced by profiles? balanced/i),
    ).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: "Save providers" }).click();
    await expect(page.getByText("Provider catalog saved.")).toBeVisible({ timeout: 10000 });
  });

  test("stores and clears a gateway-managed provider secret with masked reads only", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    await page.getByRole("button", { name: "Manage providers" }).click();

    const qwenCard = page.getByTestId("provider-card-qwen");
    await expect(qwenCard).toBeVisible({ timeout: 10000 });

    const secretField = qwenCard.getByLabel("Qwen gateway-managed API key");
    await secretField.fill("qwen-secret-value");
    await qwenCard.getByRole("button", { name: "Save secret" }).click();

    await expect(qwenCard.getByText("Gateway-managed secret stored with masked reads only.")).toBeVisible({ timeout: 10000 });
    await expect(qwenCard.getByText("Stored key: ********")).toBeVisible({ timeout: 10000 });
    await expect(qwenCard.getByText(/Mode: gateway managed/i)).toBeVisible({ timeout: 10000 });
    await expect(qwenCard.getByText(/By: admin/i)).toBeVisible({ timeout: 10000 });

    await qwenCard.getByRole("button", { name: "Clear managed secret" }).click();
    await expect(qwenCard.getByText(/falls back to env or runtime binding/i)).toBeVisible({ timeout: 10000 });
    await expect(qwenCard.getByText(/Mode: env/i)).toBeVisible({ timeout: 10000 });
    await expect(qwenCard.getByText("Stored key: ********")).not.toBeVisible();
  });

  test("invite codes section is visible", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    const inviteCodesSection = page.locator("#invite-codes");

    await expect(inviteCodesSection.getByRole("heading", { name: "GatewayBot admission" })).toBeVisible({ timeout: 10000 });
    await expect(inviteCodesSection.getByRole("cell", { name: "INV-ABC123" })).toBeVisible({ timeout: 10000 });
    await expect(inviteCodesSection.getByText(/platform admission through GatewayBot/i)).toBeVisible({ timeout: 10000 });
    await expect(inviteCodesSection.getByRole("button", { name: "Copy Command" }).first()).toBeVisible({ timeout: 10000 });
    await expect(
      inviteCodesSection.getByRole("table", { name: "Invite codes" }).getByText(/Share with the user to send to GatewayBot/i),
    ).toBeVisible({ timeout: 10000 });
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

    const authorizedUsersSection = page.locator("#authorized-users");

    await expect(authorizedUsersSection.getByRole("cell", { name: "Pending activation" })).toBeVisible({ timeout: 10000 });
    await expect(authorizedUsersSection.getByText(/Pending users can receive a fresh activation link/i)).toBeVisible({
      timeout: 10000,
    });
    await expect(authorizedUsersSection.getByText(/New PM users should usually start as pending activation/i)).toBeVisible({
      timeout: 10000,
    });
    await expect(authorizedUsersSection.getByRole("button", { name: "Reissue Activation" })).toBeVisible({ timeout: 10000 });
    const tooltipTrigger = authorizedUsersSection.getByRole("button", { name: "Feishu binding guidance" }).first();
    await expect(tooltipTrigger).toBeVisible({ timeout: 10000 });
    await tooltipTrigger.hover();
    await expect(page.getByText(/Use Feishu binding only as an admin override/i)).toBeVisible({
      timeout: 10000,
    });
  });

  test("can deep-link directly into a Queen run detail", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin?queenRun=queen-run-001");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByText("Session Runs")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Run Detail")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("queen-run-001").first()).toBeVisible({ timeout: 10000 });
  });

  test("can open platform audit from the Queen monitor", async ({ page }) => {
    await loginAs(page);
    await page.goto("/admin");
    await expect(page.getByText("Loading...")).not.toBeVisible({ timeout: 15000 });

    const auditLink = page.getByRole("link", { name: "Open platform audit" });
    await expect(auditLink).toHaveAttribute("href", "/audit?scope=platform&agent=queen%3A__platform__");

    await auditLink.click();

    await expect(page).toHaveURL(/\/audit\?scope=platform&agent=queen%3A__platform__/);
    await expect(page.getByText(/platform-level Queen events and remediation history/i)).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByRole("link", { name: "Open run" }).first()).toBeVisible({ timeout: 10000 });
  });
});
