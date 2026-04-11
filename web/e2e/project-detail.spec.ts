import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Project detail page", () => {
  test("shows project name and agents", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Xiaomi Auto", level: 1 })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Agents" })).toBeVisible({ timeout: 10000 });
  });

  test("shows scouts table", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Scouts" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("cell", { name: "Customer Group A" })).toBeVisible({ timeout: 10000 });
  });

  test("renders chart and metrics", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: /Negative Trend/i })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Recent Changes" })).toBeVisible({ timeout: 10000 });
  });

  test("shows Queen remediation events in recent project changes", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByText(/Queen restarted this project's Keeper/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Queen ·/i).first()).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open Queen run detail" }).first()).toBeVisible({ timeout: 10000 });
  });

  test("project Queen remediation link opens admin run detail", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    const runDetailLink = page.getByRole("link", { name: "Open Queen run detail" }).first();
    await expect(runDetailLink).toHaveAttribute("href", "/admin?queenRun=queen-run-001");

    await runDetailLink.click();

    await expect(page).toHaveURL(/\/admin\?queenRun=queen-run-001/);
    await expect(page.getByRole("button", { name: "Hide recent runs" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Run Detail")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("queen-run-001").first()).toBeVisible({ timeout: 10000 });
  });

  test("explains that Keeper pairing is different from platform invite codes", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByText(/different from the platform invite code used with GatewayBot/i)).toBeVisible({
      timeout: 10000,
    });
  });

  test("shows the recommended project setup order in English", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Recommended setup order" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/start in Local Chat first/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Open Local Chat" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Create a Scout room" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Feishu bot access is not configured yet.")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open Feishu Settings" }).first()).toBeVisible({ timeout: 10000 });
  });
});
