import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { AgentStatusBadge, AgentCard } from "./agent-status";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { AgentStatus } from "@/types/api";

function renderWithLanguage(ui: ReactElement) {
  return render(<DashboardLanguageProvider>{ui}</DashboardLanguageProvider>);
}

describe("AgentStatusBadge", () => {
  it("renders label for active status", () => {
    renderWithLanguage(<AgentStatusBadge status="active" />);
    expect(screen.getByText("Active")).toBeInTheDocument();
  });

  it("renders label for error status", () => {
    renderWithLanguage(<AgentStatusBadge status="error" />);
    expect(screen.getByText("Error")).toBeInTheDocument();
  });

  it("renders label for idle status", () => {
    renderWithLanguage(<AgentStatusBadge status="idle" />);
    expect(screen.getByText("Idle")).toBeInTheDocument();
  });

  it("renders label for stopped status", () => {
    renderWithLanguage(<AgentStatusBadge status="stopped" />);
    expect(screen.getByText("Stopped")).toBeInTheDocument();
  });

  it("hides label when showLabel is false", () => {
    renderWithLanguage(<AgentStatusBadge status="active" showLabel={false} />);
    expect(screen.queryByText("Active")).not.toBeInTheDocument();
  });
});

describe("AgentCard", () => {
  const baseAgent: AgentStatus = {
    agent_id: "agent-123",
    agent_type: "keeper",
    status: "active",
    last_active: null,
    error_message: null,
  };

  it("renders agent id and type", () => {
    renderWithLanguage(<AgentCard agent={baseAgent} />);
    expect(screen.getByText("agent-123")).toBeInTheDocument();
    expect(screen.getByText("Keeper")).toBeInTheDocument();
  });

  it("renders status badge", () => {
    renderWithLanguage(<AgentCard agent={baseAgent} />);
    expect(screen.getByText("Active")).toBeInTheDocument();
  });

  it("does not show error message when null", () => {
    renderWithLanguage(<AgentCard agent={baseAgent} />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows error message when present", () => {
    const agentWithError: AgentStatus = {
      ...baseAgent,
      status: "error",
      error_message: "LLM timeout after 30s",
    };
    renderWithLanguage(<AgentCard agent={agentWithError} />);
    expect(screen.getByText("LLM timeout after 30s")).toBeInTheDocument();
  });

  it("capitalizes scout agent type", () => {
    const scout: AgentStatus = { ...baseAgent, agent_type: "scout" };
    renderWithLanguage(<AgentCard agent={scout} />);
    expect(screen.getByText("Scout")).toBeInTheDocument();
  });
});
