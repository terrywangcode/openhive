import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";
import type { ConversationSessionDetail } from "@/types/api";

const longWrappingSession: ConversationSessionDetail = {
  session_id: "sess-project-alpha-long-001",
  project_id: "proj-001",
  agent_id: "keeper:projects/project_alpha_ops_review:very-long-agent-identifier-that-should-wrap",
  agent_role: "keeper",
  source: "web_direct",
  counterparty_id: "admin",
  counterparty_name: "Project Alpha Operations Review Conversation With A Very Long Counterparty Name",
  group_id: null,
  status: "active",
  message_count: 12,
  started_at: "2026-04-10T09:00:00Z",
  last_message_at: "2026-04-10T09:05:00Z",
  last_trace_id: "trace-001",
  messages: [],
};

test.describe("Project sessions page", () => {
  test("wraps long conversation content without horizontal table overflow", async ({ page }) => {
    await page.setViewportSize({ width: 1100, height: 1200 });
    await loginAs(page, {
      overrides: {
        mockProjectSessions: [longWrappingSession],
      },
    });

    await page.goto("/projects/proj-001/sessions");

    await expect(page.getByRole("heading", { name: "Conversation history" })).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByText(longWrappingSession.counterparty_name ?? "")).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByText(longWrappingSession.agent_id, { exact: false })).toBeVisible({
      timeout: 10000,
    });

    const sessionsTable = page.getByRole("table", { name: "Project sessions" });
    const responsiveWrapper = sessionsTable.locator("xpath=ancestor::div[contains(@class,'overflow-hidden')][1]");
    const legacyScrollContainer = sessionsTable.locator("xpath=ancestor::div[contains(@class,'overflow-x-auto')][1]");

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
