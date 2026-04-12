import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Usage overview", () => {
  test("renders shared primitives and lets the operator switch usage windows", async ({ page }) => {
    await loginAs(page);
    await page.goto("/usage");

    await expect(page.getByRole("heading", { name: "Usage Overview" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Cross-project token usage for projects you can access.")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Input Tokens")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Total Tokens")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Daily token trend" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Daily Usage by Model" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Project Breakdown" })).toBeVisible({ timeout: 10000 });

    const usageTabs = page.getByRole("tablist", { name: "Usage window" });
    await expect(usageTabs).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("tab", { name: "7d" })).toHaveAttribute("aria-selected", "true");

    await page.getByRole("tab", { name: "30d" }).click();
    await expect(page.getByRole("tab", { name: "30d" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText("Models observed: 2")).toBeVisible({ timeout: 10000 });
  });
});
