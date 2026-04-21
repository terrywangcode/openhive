import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { ProjectSummaryStrip } from "./project-summary-strip";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { ProjectDetail } from "@/types/api";

const project: ProjectDetail = {
  project_id: "proj-001",
  project_name: "Project Atlas",
  status: "active",
  pm_user_id: "admin",
  created_at: "2025-01-01T00:00:00Z",
  agents: [
    {
      agent_id: "keeper:proj-001",
      agent_type: "keeper",
      status: "active",
      last_active: "2025-06-01T10:00:00Z",
      error_message: null,
    },
  ],
  scouts: [],
  recent_changes: [],
};

function renderWithLanguage(ui: ReactElement) {
  return render(<DashboardLanguageProvider>{ui}</DashboardLanguageProvider>);
}

describe("ProjectSummaryStrip", () => {
  it("renders the shared project metrics", () => {
    renderWithLanguage(<ProjectSummaryStrip project={project} />);

    expect(screen.getByText("Status")).toBeInTheDocument();
    expect(screen.getByText("PM")).toBeInTheDocument();
    expect(screen.getByText("admin")).toBeInTheDocument();
    expect(screen.getByText("Scouts")).toBeInTheDocument();
    expect(screen.getByText("Recent changes")).toBeInTheDocument();
    expect(screen.getByText("Project ID")).toBeInTheDocument();
    expect(screen.getByText("proj-001")).toBeInTheDocument();
  });
});
