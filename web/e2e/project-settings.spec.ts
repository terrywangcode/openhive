import { expect, test } from "@playwright/test";
import type { ChannelInfo } from "@/types/api";
import { loginAs } from "./helpers";

test.describe("Project settings page", () => {
  test("clarifies that project channels are separate from GatewayBot", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001/settings");

    const pageCanvas = page.getByTestId("page-canvas");
    const channelsSection = page.locator("#project-channels");

    await expect(pageCanvas.getByRole("heading", { name: "Configuration", exact: true })).toBeVisible({ timeout: 10000 });
    await expect(channelsSection.getByRole("heading", { name: "Feishu Channels" })).toBeVisible({ timeout: 10000 });
    await expect(channelsSection.getByText(/These project bots stay separate from the platform GatewayBot/i)).toBeVisible({
      timeout: 10000,
    });
  });

  test("shows the next handoff when no channels are configured", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001/settings");

    const configurationStatusSection = page.locator("#configuration-status");
    const projectAiSection = page.locator("#project-ai-settings");

    await expect(configurationStatusSection.getByRole("heading", { name: "Configuration status" })).toBeVisible({ timeout: 10000 });
    await expect(projectAiSection.getByRole("heading", { name: "Project AI Settings" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Project defaults" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Allowed profiles" })).toBeVisible({ timeout: 10000 });
    await expect(projectAiSection.getByText(/Effective runtime settings/i)).toBeVisible({ timeout: 10000 });
    await expect(projectAiSection.getByText("Project role override: premium")).toBeVisible({ timeout: 10000 });
    await expect(projectAiSection.getByText("Project role override: economy")).toBeVisible({ timeout: 10000 });
    await expect(configurationStatusSection.getByText(/Finish channel setup here, then return to the project console to complete Keeper pairing/i)).toBeVisible({
      timeout: 10000,
    });
    await expect(configurationStatusSection.getByText("1. Project channel")).toBeVisible({ timeout: 10000 });
    await expect(configurationStatusSection.getByText("2. Keeper channel")).toBeVisible({ timeout: 10000 });
    await expect(configurationStatusSection.getByRole("link", { name: "Return to Project console" })).toBeVisible({ timeout: 10000 });
  });

  test("links configured projects back to Keeper pairing", async ({ page }) => {
    const mockChannels: ChannelInfo[] = [
      {
        channel_id: "ch-001",
        feishu_app_id: "cli_mock_app",
        label: "Keeper Bot",
        is_keeper: true,
      },
    ];

    await loginAs(page, {
      overrides: {
        mockChannels,
      },
    });
    await page.goto("/projects/proj-001/settings");

    await expect(page.getByText(/A Keeper channel is ready/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/generate a one-time `pair ...` command/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Return to Keeper Pairing" })).toBeVisible({ timeout: 10000 });
  });
});
