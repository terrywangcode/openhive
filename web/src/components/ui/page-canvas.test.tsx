import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PageCanvas } from "./page-canvas";

describe("PageCanvas", () => {
  it("wraps content inside the shared bordered canvas and renders breadcrumbs", () => {
    render(
      <PageCanvas
        routeContext={{
          label: "Projects",
          subtitle: "Create project workspaces, monitor setup status, and open project-specific modules.",
          parentLabel: "Operate",
        }}
      >
        <div>Projects body</div>
      </PageCanvas>,
    );

    expect(screen.getByTestId("page-canvas")).toBeInTheDocument();
    expect(screen.getByText("OpenHive Platform")).toBeInTheDocument();
    expect(screen.getByText("Operate")).toBeInTheDocument();
    expect(screen.getByText("Projects")).toBeInTheDocument();
    expect(screen.getByText("Projects body")).toBeInTheDocument();
  });
});
