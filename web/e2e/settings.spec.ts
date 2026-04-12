import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

const LANGUAGE_STORAGE_KEY = "openhive.dashboard.language";

test.describe("Settings page", () => {
  test.beforeEach(async ({ page }) => {
    await loginAs(page);
    await page.goto("/");
    await page.evaluate((storageKey: string) => {
      window.localStorage.removeItem(storageKey);
    }, LANGUAGE_STORAGE_KEY);
  });

  test("uses shared settings surfaces and keeps language preference in Settings", async ({ page }) => {
    await page.goto("/settings");
    await expect(page.getByText("Loading settings...")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Account security" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Dashboard language" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Localization policy" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Language preference lives here in Settings/i)).toBeVisible({ timeout: 10000 });
  });

  test("persists an explicit dashboard language selection", async ({ page }) => {
    await page.goto("/settings");
    await expect(page.getByText("Loading settings...")).not.toBeVisible({ timeout: 15000 });

    await page.getByLabel("Dashboard language").selectOption("zh-CN");
    await page.getByRole("button", { name: "Save language preference" }).click();

    await expect(page.getByText(/Simplified Chinese is now saved/i)).toBeVisible({ timeout: 10000 });
    await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");

    await page.reload();
    await expect(page.getByText("Loading settings...")).not.toBeVisible({ timeout: 15000 });
    await expect(page.getByLabel("Dashboard language")).toHaveValue("zh-CN");
    await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
  });
});
