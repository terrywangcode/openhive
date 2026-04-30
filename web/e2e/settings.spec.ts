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

    const settingsContainer = page.getByTestId("settings-page-container");

    await expect(settingsContainer.getByRole("heading", { name: "Account" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: /Signed in as/i })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Language" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByLabel("Display language")).toBeVisible({ timeout: 10000 });
    await expect(page.getByTestId("settings-save-language")).toBeDisabled({ timeout: 10000 });
    await expect(page.getByText(/On first visit we default to your browser language/i)).toBeVisible({ timeout: 10000 });
  });

  test("persists an explicit dashboard language selection", async ({ page }) => {
    await page.goto("/settings");
    await expect(page.getByText("Loading settings...")).not.toBeVisible({ timeout: 15000 });

    await page.getByLabel("Display language").selectOption("zh-CN");
    await page.getByTestId("settings-save-language").click();

    await expect(page.getByText(/已将 简体中文 保存为当前控制台语言/i)).toBeVisible({ timeout: 10000 });
    await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
    await expect(
      page.getByRole("navigation", { name: "Dashboard navigation" }).getByRole("link", { name: "账户", exact: true }),
    ).toBeVisible({ timeout: 10000 });
    await expect(page.getByTestId("settings-page-container").getByRole("heading", { name: "账户" })).toBeVisible({
      timeout: 10000,
    });

    await page.goto("/projects");
    await expect(page.getByRole("heading", { name: "项目" }).first()).toBeVisible({ timeout: 10000 });
    await expect(
      page.getByRole("navigation", { name: "Dashboard navigation" }).getByRole("link", { name: "项目", exact: true }),
    ).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: "新建项目" }).first()).toBeVisible({ timeout: 10000 });

    await page.reload();
    await expect(page.getByText("正在加载项目...")).not.toBeVisible({ timeout: 15000 });
    await page.goto("/settings");
    await expect(page.getByText("正在加载设置...")).not.toBeVisible({ timeout: 15000 });
    await expect(page.getByLabel("显示语言")).toHaveValue("zh-CN");
    await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
  });
});
