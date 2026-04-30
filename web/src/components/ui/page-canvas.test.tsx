import { render, screen, within } from "@testing-library/react";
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

    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(screen.getByTestId("page-canvas")).toBeInTheDocument();
    expect(within(breadcrumb).getByRole("link", { name: "OpenHive Platform" })).toHaveAttribute("href", "/projects");
    expect(within(breadcrumb).getByRole("link", { name: "Operate" })).toHaveAttribute("href", "/operate");
    expect(within(breadcrumb).queryByText("Projects")).not.toBeInTheDocument();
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

    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(breadcrumb).getByRole("link", { name: "OpenHive Platform" })).toHaveAttribute("href", "/projects");
    expect(within(breadcrumb).queryByText("Usage")).not.toBeInTheDocument();
    expect(screen.getByText("Usage body")).toBeInTheDocument();
  });

  it("keeps parent breadcrumbs on project landing pages without repeating the page title", () => {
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

    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(breadcrumb).getByRole("link", { name: "OpenHive Platform" })).toHaveAttribute("href", "/projects");
    expect(within(breadcrumb).getByRole("link", { name: "Projects" })).toHaveAttribute("href", "/projects");
    expect(within(breadcrumb).queryByText("proj-001")).not.toBeInTheDocument();
    expect(screen.getByText("Project body")).toBeInTheDocument();
  });

  it("keeps project context on detail pages without appending the current page label", () => {
    render(
      <PageCanvas
        routeContext={{
          label: "Settings",
          subtitle: "Configure this project.",
          parentLabel: "Projects",
          parentHref: "/projects",
          projectId: "proj-001",
          projectHref: "/projects/proj-001",
        }}
      >
        <div>Settings body</div>
      </PageCanvas>,
    );

    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(breadcrumb).getByRole("link", { name: "Projects" })).toHaveAttribute("href", "/projects");
    expect(within(breadcrumb).getByRole("link", { name: "proj-001" })).toHaveAttribute("href", "/projects/proj-001");
    expect(within(breadcrumb).queryByText("Settings")).not.toBeInTheDocument();
    expect(screen.getByText("Settings body")).toBeInTheDocument();
  });
});
