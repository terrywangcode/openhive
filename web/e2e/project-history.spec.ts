import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";
import type { ConversationSessionDetail } from "@/types/api";

function buildPagedSessions(count: number): ConversationSessionDetail[] {
  return Array.from({ length: count }, (_, index) => {
    const sessionNumber = count - index;
    return {
      session_id: `sess-${String(sessionNumber).padStart(3, "0")}`,
      project_id: "proj-001",
      agent_id: index % 2 === 0 ? "keeper:proj-001" : "scout:proj-001:launch-feedback",
      agent_role: index % 2 === 0 ? "keeper" : "scout",
      source: index % 2 === 0 ? "web_direct" : "web_group",
      counterparty_id: index % 2 === 0 ? "admin" : null,
      counterparty_name: `Conversation ${sessionNumber}`,
      group_id: index % 2 === 0 ? null : `room-${sessionNumber}`,
      status: "active",
      message_count: sessionNumber,
      started_at: `2025-06-${String((index % 28) + 1).padStart(2, "0")}T09:00:00Z`,
      last_message_at: `2025-06-${String((index % 28) + 1).padStart(2, "0")}T09:05:00Z`,
      last_trace_id: `trace-${String(sessionNumber).padStart(3, "0")}`,
      messages: [],
    };
  });
}

test.describe("Project sessions history", () => {
  test("can continue beyond the first 100 sessions", async ({ page }) => {
    await loginAs(page, {
      overrides: {
        mockProjectSessions: buildPagedSessions(101),
      },
    });

    await page.goto("/projects/proj-001/sessions");

    await expect(page.getByRole("heading", { name: "Conversation history" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: "Next page" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: "Next page" })).toBeEnabled();
    await expect(page.getByText("Conversation 101")).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: "Next page" }).click();

    await expect(page.getByText("Conversation 1")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("101-101 of 101 sessions")).toBeVisible({ timeout: 10000 });
  });
});
