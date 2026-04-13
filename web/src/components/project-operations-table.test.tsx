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
  it("renders project identity and operational metrics in the list layout", () => {
    render(<ProjectOperationsTable projects={[baseProject]} currentProjectId="proj-abc" />);

    expect(screen.getByText("Xiaomi Auto")).toBeInTheDocument();
    expect(screen.getByText("Current project")).toBeInTheDocument();
    expect(screen.getByText("5 flagged")).toBeInTheDocument();
    expect(screen.getByText("2 pending review")).toBeInTheDocument();
    expect(screen.getByText("Keeper pairing")).toBeInTheDocument();
    expect(screen.getByText("3 scouts")).toBeInTheDocument();
  });

  it("renders explicit row actions instead of wrapping the full row in one link", () => {
    render(<ProjectOperationsTable projects={[baseProject]} />);

    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("href", "/projects/proj-abc");
    expect(screen.getByRole("link", { name: "Audit" })).toHaveAttribute("href", "/audit?projectId=proj-abc");
    expect(screen.queryByText("Current project")).not.toBeInTheDocument();
  });

  it("renders the not-configured summary for projects without a forager", () => {
    render(<ProjectOperationsTable projects={[{ ...baseProject, forager_status: null }]} />);

    expect(screen.getByText(/Forager is not configured yet/i)).toBeInTheDocument();
  });
});
