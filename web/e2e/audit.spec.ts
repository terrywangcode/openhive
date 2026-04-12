import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Audit log page", () => {
  test("uses the full dashboard content width", async ({ page }) => {
    await loginAs(page);
    await page.goto("/audit");

    const container = page.getByTestId("audit-page-container");
    await expect(container).toBeVisible({ timeout: 10000 });

    const box = await container.boundingBox();
    expect(box).not.toBeNull();
    expect(box?.width ?? 0).toBeGreaterThan(1100);
  });

  test("defaults to project audit mode", async ({ page }) => {
    await loginAs(page);
    await page.goto("/audit");
    await expect(page.getByRole("heading", { name: "Audit Log" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Select a project to view its audit log.")).toBeVisible({ timeout: 10000 });
  });

  test("can open platform events for Queen", async ({ page }) => {
    await loginAs(page);
    await page.goto("/audit?scope=platform&agent=queen%3A__platform__");

    await expect(page.getByRole("tab", { name: "Platform events" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText(/platform-level Queen events and remediation history/i)).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByText(/Queen restarted Keeper/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Inspector" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Selected change details/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open Queen run detail" }).first()).toBeVisible({ timeout: 10000 });
  });

  test("platform Queen audit link opens admin run detail", async ({ page }) => {
    await loginAs(page);
    await page.goto("/audit?scope=platform&agent=queen%3A__platform__");

    const runDetailLink = page.getByRole("link", { name: "Open Queen run detail" }).first();
    await expect(runDetailLink).toHaveAttribute("href", "/admin?queenRun=queen-run-001");

    await runDetailLink.click();

    await expect(page).toHaveURL(/\/admin\?queenRun=queen-run-001/);
    await expect(page.getByRole("button", { name: "Hide recent runs" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Run Detail")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("queen-run-001").first()).toBeVisible({ timeout: 10000 });
  });
});
