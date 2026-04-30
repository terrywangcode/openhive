import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";
import type { AgentRunListItem } from "@/types/api";

function buildPagedRuns(count: number): AgentRunListItem[] {
  const baseTimestamp = Date.parse("2025-06-30T10:40:00Z");
  return Array.from({ length: count }, (_, index) => {
    const runNumber = count - index;
    const startedAt = new Date(baseTimestamp - index * 60_000).toISOString();
    const finishedAt = new Date(baseTimestamp - index * 60_000 + 8_000).toISOString();
    return {
      run_id: `run-${String(runNumber).padStart(3, "0")}`,
      trace_id: `trace-${String(runNumber).padStart(3, "0")}`,
      project_id: "proj-001",
      agent_id: index % 2 === 0 ? "keeper:proj-001" : "scout:proj-001:launch-ops",
      role: index % 2 === 0 ? "keeper" : "scout",
      invocation_source: index % 2 === 0 ? "web_direct" : "web_group",
      sender_name: index % 2 === 0 ? "Admin User" : "Launch Signals",
      status: "completed",
      llm_calls: 2,
      tool_calls: 1,
      total_input_tokens: 1000 + index,
      total_output_tokens: 500 + index,
      duration_ms: 4000 + index,
      started_at: startedAt,
      finished_at: finishedAt,
    };
  });
}

test.describe("Project runs page", () => {
  test("can continue beyond the first 100 runs", async ({ page }) => {
    await loginAs(page, {
      overrides: {
        mockProjectRuns: buildPagedRuns(135),
      },
    });

    await page.goto("/projects/proj-001/runs");

    await expect(page.getByRole("heading", { name: "Run history" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: "Next page" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: "Next page" })).toBeEnabled();
    await expect(page.getByText("1-100 of 135 runs")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("run-101")).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: "Next page" }).click();

    await expect(page.getByText("run-035")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("101-135 of 135 runs")).toBeVisible({ timeout: 10000 });
  });
});
