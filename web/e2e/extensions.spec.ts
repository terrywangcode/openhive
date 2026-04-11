import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Extension Hub", () => {
  test("renders the merged extension catalog with dashboard-width layout", async ({ page }) => {
    await loginAs(page);
    await page.goto("/extensions");

    const container = page.getByTestId("extensions-page-container");
    await expect(container).toBeVisible({ timeout: 10000 });

    const box = await container.boundingBox();
    expect(box).not.toBeNull();
    expect(box?.width ?? 0).toBeGreaterThan(1100);

    await expect(page.getByRole("heading", { name: "Extension Hub" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Plugin Alpha")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Plugin Beta")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Bundle Gamma")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Configured sources" })).toBeVisible({ timeout: 10000 });
    const sourcesSection = page.locator("section").filter({
      has: page.getByRole("heading", { name: "Configured sources" }),
    });
    await expect(sourcesSection.getByText("Private Registry", { exact: true })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Sync needs attention")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Governance context" })).toBeVisible({ timeout: 10000 });
  });

  test("filters the catalog by source, trust tier, and type", async ({ page }) => {
    await loginAs(page);
    await page.goto("/extensions");

    await page.getByLabel("Source").selectOption("local_upload");
    await expect(page.getByText("Plugin Beta")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Plugin Alpha")).not.toBeVisible();

    await page.getByRole("button", { name: "Clear filters" }).click();
    await page.getByLabel("Trust tier").selectOption("private_signed");
    await expect(page.getByText("Bundle Gamma")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Plugin Beta")).not.toBeVisible();

    await page.getByRole("button", { name: "Clear filters" }).click();
    await page.getByLabel("Type").selectOption("bundle");
    await expect(page.getByText("Bundle Gamma")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Plugin Alpha")).not.toBeVisible();
  });

  test("shows provider compatibility on catalog cards and detail pages", async ({ page }) => {
    await loginAs(page);
    await page.goto("/extensions");

    const bundleGammaCard = page.locator("article").filter({ hasText: "Bundle Gamma" });
    await expect(bundleGammaCard).toBeVisible({ timeout: 10000 });
    await expect(bundleGammaCard.getByText("Wechat")).toBeVisible({ timeout: 10000 });

    await bundleGammaCard.getByRole("link", { name: "View details" }).click();

    await expect(page).toHaveURL(/\/extensions\/bundle\.gamma/);
    const channelsSection = page.locator("section").filter({
      has: page.getByRole("heading", { name: "Channels" }),
    });
    await expect(channelsSection.getByText("Wechat")).toBeVisible({ timeout: 10000 });
    const governanceSection = page.locator("section").filter({
      has: page.getByRole("heading", { name: "Governance context" }),
    });
    await expect(governanceSection.getByText("Published channels")).toBeVisible({ timeout: 10000 });
  });

  test("installs an extension from the hub and enables it from the detail page", async ({ page }) => {
    await loginAs(page);
    await page.goto("/extensions");

    const pluginBetaCard = page.locator("article").filter({ hasText: "Plugin Beta" });
    await expect(pluginBetaCard).toBeVisible({ timeout: 10000 });

    await pluginBetaCard.getByRole("button", { name: "Install" }).click();
    await expect(pluginBetaCard.getByText("Installed and disabled")).toBeVisible({ timeout: 10000 });

    await pluginBetaCard.getByRole("link", { name: "View details" }).click();

    await expect(page).toHaveURL(/\/extensions\/plugin\.beta/);
    await expect(page.getByRole("heading", { name: "Plugin Beta" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Source", exact: true })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Trust and review" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Source observability" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Governance context" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Install state" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Local packages update on upload")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open audit log" })).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: "Enable" }).click();
    await expect(
      page.locator("span").filter({ hasText: "Installed and enabled" }).first(),
    ).toBeVisible({ timeout: 10000 });
  });
});
