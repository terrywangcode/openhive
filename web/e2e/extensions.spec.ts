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
    expect(box?.width ?? 0).toBeGreaterThan(900);

    await expect(page.getByRole("heading", { name: "Extension Hub" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Plugin Alpha")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Plugin Beta")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Bundle Gamma")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Document Assistant Bundle")).toBeVisible({ timeout: 10000 });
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
    const sourceSection = page.locator("#extension-source");
    const trustSection = page.locator("#extension-trust-review");
    const observabilitySection = page.locator("#extension-source-observability");
    const governanceSection = page.locator("#extension-governance-context");
    const installStateSection = page.locator("#extension-install-state");

    await expect(page.getByRole("heading", { name: "Plugin Beta" })).toBeVisible({ timeout: 10000 });
    await expect(sourceSection.getByRole("heading", { name: "Source", exact: true })).toBeVisible({ timeout: 10000 });
    await expect(trustSection.getByRole("heading", { name: "Trust and review" })).toBeVisible({ timeout: 10000 });
    await expect(observabilitySection.getByRole("heading", { name: "Source observability" })).toBeVisible({ timeout: 10000 });
    await expect(governanceSection.getByRole("heading", { name: "Governance context" })).toBeVisible({ timeout: 10000 });
    await expect(installStateSection.getByRole("heading", { name: "Install state" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Local packages update on upload")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open audit log" })).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: "Enable" }).click();
    await expect(
      page.locator("span").filter({ hasText: "Installed and enabled" }).first(),
    ).toBeVisible({ timeout: 10000 });
  });

  test("installs, enables, and grants PM access for the document starter bundle", async ({ page }) => {
    await loginAs(page);
    await page.goto("/extensions");

    const documentBundleCard = page.locator("article").filter({ hasText: "Document Assistant Bundle" });
    await expect(documentBundleCard).toBeVisible({ timeout: 10000 });

    await documentBundleCard.getByRole("button", { name: "Install" }).click();
    await expect(documentBundleCard.getByText("Installed and disabled")).toBeVisible({ timeout: 10000 });

    await documentBundleCard.getByRole("link", { name: "View details" }).click();

    await expect(page).toHaveURL(/\/extensions\/bundle\.document\.assistant/);
    await page.getByRole("button", { name: "Enable" }).click();
    await expect(
      page.locator("span").filter({ hasText: "Installed and enabled" }).first(),
    ).toBeVisible({ timeout: 10000 });

    const accessSection = page.locator("#extension-assignment");

    await expect(accessSection.getByRole("heading", { name: "PM access" })).toBeVisible({ timeout: 10000 });
    await expect(accessSection.getByText("Grant this extension to PM accounts.")).toBeVisible({ timeout: 10000 });
    await expect(accessSection.getByLabel("PM user")).toHaveValue("viewer", { timeout: 10000 });
    await expect(accessSection.getByText("Not entitled")).toBeVisible({ timeout: 10000 });
    await expect(accessSection.getByRole("heading", { name: "Allowed PM operations" })).toBeVisible({ timeout: 10000 });
    await expect(accessSection.getByRole("button", { name: "Grant extension" })).toBeVisible({ timeout: 10000 });

    await accessSection.getByRole("button", { name: "Grant extension" }).click();

    await expect(accessSection.getByText("Extension grant created.")).toBeVisible({ timeout: 10000 });
    await expect(accessSection.getByText("PM entitled").first()).toBeVisible({ timeout: 10000 });
    await expect(accessSection.getByRole("button", { name: "Update grant" })).toBeDisabled({ timeout: 10000 });
  });
});
