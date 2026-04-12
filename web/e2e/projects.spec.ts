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

    await expect(page.getByRole("heading", { name: "Create your first project" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/run one Keeper plus Scout loop/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Open Local Chat" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Add Feishu later" })).toBeVisible({ timeout: 10000 });
  });

  test("renders project rows with explicit actions", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects...")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByText("Xiaomi Auto")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Test Project")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open workspace" }).first()).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Local Chat" }).first()).toBeVisible({ timeout: 10000 });
  });

  test("supports search and status filters", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects...")).not.toBeVisible({ timeout: 15000 });

    await page.getByLabel("Search").fill("Test");
    await expect(page.getByText("Test Project")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Xiaomi Auto")).not.toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: "Clear filters" }).click();
    await page.getByLabel("Status").selectOption("active");
    await expect(page.getByText("2 projects")).toBeVisible({ timeout: 10000 });
  });

  test("project rows show status info", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects...")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByText("2 projects")).toBeVisible({ timeout: 10000 });
  });

  test("create project button is visible", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects...")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("button", { name: /New Project/i })).toBeVisible({ timeout: 10000 });
  });

  test("redirects into the project setup flow after creating a project", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects");
    await expect(page.getByText("Loading projects...")).not.toBeVisible({ timeout: 15000 });

    await page.getByRole("button", { name: /New Project/i }).click();
    await page.getByLabel("Project Name").fill("Xiaomi Auto");
    await page.getByRole("button", { name: "Create Project" }).click();

    await expect(page).toHaveURL(/\/projects\/proj-001\?setup=created/);
    await expect(page.getByRole("heading", { name: "Project created" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Recommended setup order" })).toBeVisible({ timeout: 10000 });
  });
});
