import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { ProjectOperationsTable } from "./project-operations-table";
import type { ProjectSummary } from "@/types/api";

const baseProject: ProjectSummary = {
  project_id: "proj-abc",
  project_name: "Xiaomi Auto",
  status: "active",
  pm_user_id: "user-1",
  keeper_status: "active",
  scout_count: 3,
  forager_status: "running",
  today_negative_count: 5,
  pending_feedback_count: 2,
  created_at: "2024-01-15T08:00:00Z",
};

describe("ProjectOperationsTable", () => {
  it("renders project identity and operational metrics", () => {
    render(<ProjectOperationsTable projects={[baseProject]} />);

    expect(screen.getByText("Xiaomi Auto")).toBeInTheDocument();
    expect(screen.getByText("PM user-1")).toBeInTheDocument();
    expect(screen.getByText("3 scouts")).toBeInTheDocument();
    expect(screen.getByText("5 negative today")).toBeInTheDocument();
    expect(screen.getByText("2 pending feedback")).toBeInTheDocument();
  });

  it("renders explicit row actions instead of wrapping the full row in one link", () => {
    render(<ProjectOperationsTable projects={[baseProject]} />);

    expect(screen.getByRole("link", { name: "Open workspace" })).toHaveAttribute("href", "/projects/proj-abc");
    expect(screen.getByRole("link", { name: "Local Chat" })).toHaveAttribute("href", "/projects/proj-abc/local-chat");
  });

  it("renders fallback for projects without a forager configured", () => {
    render(<ProjectOperationsTable projects={[{ ...baseProject, forager_status: null }]} />);

    expect(screen.getByText("Forager not configured")).toBeInTheDocument();
  });
});
