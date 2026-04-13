import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  InviteCodesMobileList,
  QueenRunsMobileList,
  UsersMobileList,
} from "./admin-client-page";
import type { AgentRunListItem, AuthorizedUser, InviteCodeInfo } from "@/types/api";

const baseRun: AgentRunListItem = {
  run_id: "run-001",
  trace_id: "trace-001-very-long-value",
  project_id: "__platform__",
  agent_id: "queen:__platform__",
  role: "queen",
  invocation_source: "scheduler",
  sender_name: null,
  status: "failed",
  llm_calls: 4,
  tool_calls: 2,
  total_input_tokens: 1200,
  total_output_tokens: 300,
  duration_ms: 4200,
  started_at: "2026-04-10T09:00:00Z",
  finished_at: "2026-04-10T09:00:05Z",
};

const baseUser: AuthorizedUser = {
  username: "pm_viewer",
  role: "pm",
  status: "pending_activation",
  activation_expires_at: "2026-04-12T09:00:00Z",
  feishu_user_id: "ou_very_long_user_identifier",
  invited_by: "admin",
  created_at: "2026-04-10T09:00:00Z",
};

const baseCode: InviteCodeInfo = {
  code: "INVITE-1234",
  created_by: "admin",
  used_by: null,
  used_at: null,
  expires_at: "2026-04-12T09:00:00Z",
  status: "active",
};

describe("QueenRunsMobileList", () => {
  it("renders compact mobile cards with summary metadata and active state copy", async () => {
    const onSelectRun = vi.fn();
    render(
      <QueenRunsMobileList
        runs={[baseRun]}
        activeRunId={null}
        onSelectRun={onSelectRun}
      />,
    );

    expect(screen.getByText("Queen run")).toBeInTheDocument();
    expect(screen.getByText("Duration")).toBeInTheDocument();
    expect(screen.getByText("Usage")).toBeInTheDocument();
    expect(screen.getByText("Open details")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button"));
    expect(onSelectRun).toHaveBeenCalledWith(baseRun.run_id);
  });
});

describe("UsersMobileList", () => {
  it("renders wrapped metadata cards and full-width action buttons", () => {
    render(
      <UsersMobileList
        users={[baseUser]}
        onBind={vi.fn()}
        onReset={vi.fn()}
        onReissue={vi.fn()}
        reissuingUsername={null}
      />,
    );

    expect(screen.getByText("Authorized user")).toBeInTheDocument();
    expect(screen.getByText("Feishu")).toBeInTheDocument();
    expect(screen.getByText("Invited by")).toBeInTheDocument();

    const bindButton = screen.getByRole("button", { name: "Edit Feishu ID" });
    expect(bindButton).toHaveClass("w-full");
    expect(bindButton).toHaveClass("justify-center");

    const reissueButton = screen.getByRole("button", { name: "Reissue Activation" });
    expect(reissueButton).toHaveClass("sm:col-span-2");
  });
});

describe("InviteCodesMobileList", () => {
  it("renders invitation metadata cards and a full-width copy action", () => {
    render(
      <InviteCodesMobileList
        codes={[baseCode]}
        copiedCommandCode={null}
        copyErrorCode={null}
        onCopy={vi.fn()}
      />,
    );

    expect(screen.getByText("Invite code")).toBeInTheDocument();
    expect(screen.getByText("Expires")).toBeInTheDocument();
    expect(screen.getByText("Used by")).toBeInTheDocument();

    const copyButton = screen.getByRole("button", { name: "Copy Command" });
    expect(copyButton).toHaveClass("w-full");
    expect(copyButton).toHaveClass("justify-center");
  });
});
