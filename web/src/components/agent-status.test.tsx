import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { AgentStatusBadge, AgentCard } from "./agent-status";
import type { AgentStatus } from "@/types/api";

describe("AgentStatusBadge", () => {
  it("renders label for active status", () => {
    render(<AgentStatusBadge status="active" />);
    expect(screen.getByText("Active")).toBeInTheDocument();
  });

  it("renders label for error status", () => {
    render(<AgentStatusBadge status="error" />);
    expect(screen.getByText("Error")).toBeInTheDocument();
  });

  it("renders label for idle status", () => {
    render(<AgentStatusBadge status="idle" />);
    expect(screen.getByText("Idle")).toBeInTheDocument();
  });

  it("renders label for stopped status", () => {
    render(<AgentStatusBadge status="stopped" />);
    expect(screen.getByText("Stopped")).toBeInTheDocument();
  });

  it("hides label when showLabel is false", () => {
    render(<AgentStatusBadge status="active" showLabel={false} />);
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
    render(<AgentCard agent={baseAgent} />);
    expect(screen.getByText("agent-123")).toBeInTheDocument();
    expect(screen.getByText("Keeper")).toBeInTheDocument();
  });

  it("renders status badge", () => {
    render(<AgentCard agent={baseAgent} />);
    expect(screen.getByText("Active")).toBeInTheDocument();
  });

  it("does not show error message when null", () => {
    render(<AgentCard agent={baseAgent} />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows error message when present", () => {
    const agentWithError: AgentStatus = {
      ...baseAgent,
      status: "error",
      error_message: "LLM timeout after 30s",
    };
    render(<AgentCard agent={agentWithError} />);
    expect(screen.getByText("LLM timeout after 30s")).toBeInTheDocument();
  });

  it("capitalizes scout agent type", () => {
    const scout: AgentStatus = { ...baseAgent, agent_type: "scout" };
    render(<AgentCard agent={scout} />);
    expect(screen.getByText("Scout")).toBeInTheDocument();
  });
});
