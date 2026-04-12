import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

const routes = [
  {
    name: "sessions",
    path: "/projects/proj-001/sessions",
    tab: "Sessions",
    heading: "Conversation history",
    assertion: "Admin User",
    assertionKind: "text",
  },
  {
    name: "runs",
    path: "/projects/proj-001/runs",
    tab: "Runs",
    heading: "Run history",
    assertion: "run-keeper-local-001",
    assertionKind: "text",
  },
  {
    name: "prompt review",
    path: "/projects/proj-001/prompts",
    tab: "Prompt Review",
    heading: "Prompt review workspace",
    assertion: "Prompt decisions",
    assertionKind: "text",
  },
  {
    name: "project settings",
    path: "/projects/proj-001/settings",
    tab: "Project Settings",
    heading: "Project Settings",
    assertion: "Feishu Channels",
    assertionKind: "heading",
  },
  {
    name: "usage",
    path: "/projects/proj-001/usage",
    tab: "Usage",
    heading: "Daily Usage by Model",
    assertion: "Agent Breakdown",
    assertionKind: "heading",
  },
] as const;

test.describe("Project workspace routes", () => {
  for (const route of routes) {
    test(`renders shared workspace chrome on ${route.name}`, async ({ page }) => {
      await loginAs(page);
      await page.goto(route.path);
      const canvas = page.getByTestId("page-canvas");

      await expect(canvas.getByRole("link", { name: route.tab })).toHaveAttribute("aria-current", "page", {
        timeout: 10000,
      });
      await expect(canvas.getByText("Workspace", { exact: true })).toBeVisible({ timeout: 10000 });
      await expect(canvas.getByText("Recent changes", { exact: true })).toBeVisible({ timeout: 10000 });
      await expect(canvas.getByRole("heading", { name: route.heading })).toBeVisible({ timeout: 10000 });
      if (route.assertionKind === "heading") {
        await expect(canvas.getByRole("heading", { name: route.assertion })).toBeVisible({ timeout: 10000 });
      } else {
        await expect(canvas.getByText(route.assertion)).toBeVisible({ timeout: 10000 });
      }
    });
  }
});
