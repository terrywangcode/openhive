import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PageCanvas } from "./page-canvas";

describe("PageCanvas", () => {
  it("renders breadcrumbs and content inside the shared canvas", () => {
    render(
      <PageCanvas
        routeContext={{
          label: "Projects",
          subtitle: "Create project workspaces, monitor setup status, and open project-specific modules.",
          parentLabel: "Operate",
          parentHref: "/operate",
        }}
      >
        <div>Projects body</div>
      </PageCanvas>,
    );

    expect(screen.getByTestId("page-canvas")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "OpenHive Platform" })).toHaveAttribute("href", "/projects");
    expect(screen.getByRole("link", { name: "Operate" })).toHaveAttribute("href", "/operate");
    expect(screen.getByText("Projects")).toBeInTheDocument();
    expect(screen.getByText("Projects body")).toBeInTheDocument();
  });

  it("keeps a lightweight platform breadcrumb on top-level pages", () => {
    render(
      <PageCanvas
        routeContext={{
          label: "Usage",
          subtitle: "Track platform usage.",
        }}
      >
        <div>Usage body</div>
      </PageCanvas>,
    );

    expect(screen.getByRole("link", { name: "OpenHive Platform" })).toHaveAttribute("href", "/projects");
    expect(screen.getByText("Usage")).toBeInTheDocument();
    expect(screen.getByText("Usage body")).toBeInTheDocument();
  });

  it("uses the project id as the current crumb on project landing pages", () => {
    render(
      <PageCanvas
        routeContext={{
          label: "proj-001",
          subtitle: "Operate this project.",
          parentLabel: "Projects",
          parentHref: "/projects",
          projectId: "proj-001",
          projectHref: "/projects/proj-001",
        }}
      >
        <div>Project body</div>
      </PageCanvas>,
    );

    expect(screen.getByRole("link", { name: "OpenHive Platform" })).toHaveAttribute("href", "/projects");
    expect(screen.getByRole("link", { name: "Projects" })).toHaveAttribute("href", "/projects");
    expect(screen.getByText("proj-001")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "proj-001" })).not.toBeInTheDocument();
    expect(screen.getByText("Project body")).toBeInTheDocument();
  });
});
