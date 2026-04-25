import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";
import type { TokenUsageDayRow, TokenUsageScopeRow } from "@/types/api";

const longUsageWindow: TokenUsageDayRow[] = [
  {
    date: "2026-04-10",
    model: "gpt-5.4-enterprise-tier-with-a-very-long-model-identifier",
    input_tokens: 1200,
    output_tokens: 800,
  },
];

const longProjectUsage: TokenUsageScopeRow[] = [
  {
    scope_id: "proj-001-with-a-very-long-operational-identifier-that-should-wrap-cleanly",
    model: "gpt-5.4-enterprise-tier-with-a-very-long-model-identifier",
    input_tokens: 2400,
    output_tokens: 1700,
    cache_read_tokens: 0,
    cache_write_tokens: 0,
    request_count: 12,
    error_count: 0,
    estimated_cost_usd: 2.14,
  },
];

test.describe("Usage overview", () => {
  test("renders shared primitives and lets the operator switch usage windows", async ({ page }) => {
    await loginAs(page);
    await page.goto("/usage");

    await expect(page.getByRole("heading", { name: "Account monitoring", exact: true })).toBeVisible({ timeout: 10000 });
    await expect(
      page.getByText("Cross-project usage, model mix, and account-level operating signals across the current account."),
    ).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Input Tokens")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Total Tokens")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Daily usage by model" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Project Breakdown" })).toBeVisible({ timeout: 10000 });

    const usageTabs = page.getByRole("tablist", { name: "Usage window" });
    await expect(usageTabs).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("tab", { name: "30d" })).toHaveAttribute("aria-selected", "true");

    await page.getByRole("tab", { name: "14d" }).click();
    await expect(page.getByRole("tab", { name: "14d" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText("Last 14 days", { exact: true }).first()).toBeVisible({ timeout: 10000 });
  });

  test("keeps long project and model identifiers inspectable without horizontal table scrolling", async ({ page }) => {
    await page.setViewportSize({ width: 1180, height: 1200 });
    await loginAs(page, {
      overrides: {
        mockTokenUsage: longUsageWindow,
        mockAgentTokenUsage: longProjectUsage,
      },
    });
    await page.goto("/usage");

    const projectBreakdownTable = page.getByRole("table", { name: "Project usage breakdown" });
    await expect(projectBreakdownTable.getByText(longProjectUsage[0].scope_id)).toBeVisible({ timeout: 10000 });
    await expect(projectBreakdownTable.getByText(longProjectUsage[0].model)).toBeVisible({ timeout: 10000 });

    const legacyScrollContainer = projectBreakdownTable.locator("xpath=ancestor::div[contains(@class,'overflow-x-auto')][1]");
    const responsiveWrapper = projectBreakdownTable.locator("xpath=ancestor::div[contains(@class,'overflow-hidden')][1]");

    await expect(legacyScrollContainer).toHaveCount(0);
    await expect(responsiveWrapper).toBeVisible({ timeout: 10000 });

    const overflow = await responsiveWrapper.evaluate((element) => ({
      clientWidth: element.clientWidth,
      scrollWidth: element.scrollWidth,
      overflow: element.scrollWidth - element.clientWidth,
    }));

    expect(overflow.overflow).toBeLessThanOrEqual(1);
  });
});
