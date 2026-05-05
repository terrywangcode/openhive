import { expect, test, type Locator } from "@playwright/test";
import { loginAs } from "./helpers";

type WorkspaceRoute = {
  name: string;
  path: string;
  tab: string;
  heading: string;
  assertion: string;
  assertionKind: "text" | "heading";
  assertionSelector?: string;
};

const routes: WorkspaceRoute[] = [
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
    name: "skill evolution",
    path: "/projects/proj-001/skill-evolution",
    tab: "Skill Evolution",
    heading: "Skill Evolution",
    assertion: "Prompt decisions",
    assertionKind: "text",
  },
  {
    name: "project settings",
    path: "/projects/proj-001/settings",
    tab: "Configuration",
    heading: "Configuration",
    assertion: "Feishu Channels",
    assertionKind: "text",
    assertionSelector: "#project-channels",
  },
  {
    name: "usage",
    path: "/projects/proj-001/usage",
    tab: "Monitoring",
    heading: "Daily Usage by Model",
    assertion: "Agent Breakdown",
    assertionKind: "heading",
  },
  {
    name: "work runs",
    path: "/projects/proj-001/work-runs",
    tab: "Work Runs",
    heading: "Work Runs",
    assertion: "Work Run review",
    assertionKind: "heading",
  },
];

test.describe("Project workspace routes", () => {
  for (const route of routes) {
    test(`renders shared workspace chrome on ${route.name}`, async ({ page }) => {
      await loginAs(page);
      await page.goto(route.path);
      const canvas = page.getByTestId("page-canvas");
      const scope = getAssertionScope(canvas, route);
      const projectNavigation = canvas.getByRole("navigation", { name: "Project console navigation" });

      await expect(projectNavigation.getByRole("link", { name: route.tab, exact: true })).toHaveAttribute("aria-current", "page", {
        timeout: 10000,
      });
      await expect(canvas.getByRole("heading", { name: "Project Atlas", exact: true })).toBeVisible({ timeout: 10000 });
      await expect(projectNavigation).toBeVisible({
        timeout: 10000,
      });
      await expect(canvas.getByText("Recent changes", { exact: true })).toBeVisible({ timeout: 10000 });
      await expect(canvas.getByRole("heading", { name: route.heading, exact: true })).toBeVisible({ timeout: 10000 });
      if (route.assertionKind === "heading") {
        await expect(scope.getByRole("heading", { name: route.assertion, exact: true })).toBeVisible({ timeout: 10000 });
      } else {
        await expect(scope.getByText(route.assertion)).toBeVisible({ timeout: 10000 });
      }
    });
  }

  test("lets an operator approve an awaiting sandbox patch from the dashboard", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001/work-runs");

    await expect(page.getByRole("heading", { name: "Work Runs" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: /modify_project_asset task-002/i })).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByText("Review the generated summary, report, patch, deck, or diagnostic output before deciding")).toBeVisible({
      timeout: 10000,
    });

    await page.getByRole("button", { name: "Approve run" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Approve run" }).click();

    await expect(page.getByRole("button", { name: "Approve run" })).toHaveCount(0);
    await expect(page.getByText("Patch is not applied yet.")).toHaveCount(0);
    await expect(page.getByRole("button", { name: /modify_project_asset task-002 applied/i })).toBeVisible({
      timeout: 10000,
    });
  });
});

function getAssertionScope(canvas: Locator, route: WorkspaceRoute): Locator {
  if (!route.assertionSelector) {
    return canvas;
  }
  return canvas.locator(route.assertionSelector);
}
