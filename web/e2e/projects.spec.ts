import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Projects list", () => {
  test("guides first-time users from the empty projects state", async ({ page }) => {
    await loginAs(page, {
      overrides: {
        mockProjects: [],
      },
    });
    await page.goto("/projects");

    await expect(page.getByText("First-run path")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Start with a guided sample workspace" })).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByRole("heading", { name: "Template-led entry" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Operational walkthrough" })).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByRole("heading", { name: "Governed review" })).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: "Open guided sample" }).first().click();
    await expect(page).toHaveURL("/projects/sample-operations-review");
  });

  test("renders project rows with explicit actions", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects...")).not.toBeVisible({ timeout: 15000 });

    const atlasRow = page.locator("article").filter({ hasText: "Project Atlas" });
    const testProjectRow = page.locator("article").filter({ hasText: "Test Project" });

    await expect(atlasRow).toBeVisible({ timeout: 10000 });
    await expect(testProjectRow).toBeVisible({ timeout: 10000 });
    await expect(atlasRow.getByRole("link", { name: "Open" })).toBeVisible({ timeout: 10000 });
    await expect(atlasRow.getByRole("link", { name: "Audit" })).toBeVisible({ timeout: 10000 });
  });

  test("supports search and status filters", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects...")).not.toBeVisible({ timeout: 15000 });

    await page.getByLabel("Search").fill("Test");
    await expect(page.locator("article").filter({ hasText: "Test Project" })).toBeVisible({ timeout: 10000 });
    await expect(page.locator("article").filter({ hasText: "Project Atlas" })).toHaveCount(0);

    await page.getByLabel("Search").fill("");
    await page.getByLabel("Project status").selectOption("active");
    await expect(page.getByText("2 projects", { exact: true })).toBeVisible({ timeout: 10000 });
  });

  test("project rows show status info", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects...")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByText("2 projects", { exact: true })).toBeVisible({ timeout: 10000 });
  });

  test("create project button is visible", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects...")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("button", { name: /New project/i }).first()).toBeVisible({ timeout: 10000 });
  });

  test("redirects into the project setup flow after creating a project", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects...")).not.toBeVisible({ timeout: 15000 });

    await page.getByRole("button", { name: /New project/i }).first().click();
    await page.getByLabel(/Project name/i).fill("Project Atlas");
    await page.getByRole("button", { name: /Create project/i }).click();

    await expect(page).toHaveURL(/\/projects\/proj-001\?setup=created/);
    await expect(page.getByRole("heading", { name: "Project created" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Setup checklist" })).toBeVisible({ timeout: 10000 });
  });
});
