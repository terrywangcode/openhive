import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { ProjectOperationsTable } from "./project-operations-table";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { ProjectSummary } from "@/types/api";

const baseProject: ProjectSummary = {
  project_id: "proj-abc",
  project_name: "Project Atlas",
  status: "active",
  pm_user_id: "user-1",
  keeper_status: "active",
  scout_count: 3,
  pipeline_status: "running",
  today_signal_count: 5,
  pending_signal_count: 2,
  created_at: "2024-01-15T08:00:00Z",
};

function renderWithLanguage(ui: ReactElement) {
  return render(<DashboardLanguageProvider>{ui}</DashboardLanguageProvider>);
}

describe("ProjectOperationsTable", () => {
  it("renders project identity and operational metrics in the list layout", () => {
    renderWithLanguage(<ProjectOperationsTable projects={[baseProject]} currentProjectId="proj-abc" />);

    expect(screen.getByText("Project Atlas")).toBeInTheDocument();
    expect(screen.getByText("Current project")).toBeInTheDocument();
    expect(screen.getByText("5 flagged")).toBeInTheDocument();
    expect(screen.getByText("2 pending review")).toBeInTheDocument();
    expect(screen.getByText("Keeper pairing")).toBeInTheDocument();
    expect(screen.getByText("3 scouts")).toBeInTheDocument();
  });

  it("renders explicit row actions instead of wrapping the full row in one link", () => {
    renderWithLanguage(<ProjectOperationsTable projects={[baseProject]} />);

    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("href", "/projects/proj-abc");
    expect(screen.getByRole("link", { name: "Audit" })).toHaveAttribute("href", "/audit?projectId=proj-abc");
    expect(screen.queryByText("Current project")).not.toBeInTheDocument();
  });

  it("renders the not-configured summary for projects without a pipeline", () => {
    renderWithLanguage(<ProjectOperationsTable projects={[{ ...baseProject, pipeline_status: null }]} />);

    expect(screen.getByText(/Pipeline is not configured yet/i)).toBeInTheDocument();
  });
});
