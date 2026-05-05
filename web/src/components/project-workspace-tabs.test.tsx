import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { ProjectWorkspaceTabs } from "./project-workspace-tabs";

vi.mock("next/navigation", () => ({
  usePathname: () => "/projects/proj-001/runs",
}));

describe("ProjectWorkspaceTabs", () => {
  it("marks the current workspace route as active", () => {
    render(<ProjectWorkspaceTabs projectId="proj-001" />);

    expect(screen.getByRole("link", { name: "Runs" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Overview" })).not.toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Observe")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Local Chat" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Action Inbox" })).toHaveAttribute("href", "/projects/proj-001/action-inbox");
    expect(screen.getByRole("link", { name: "Skill Evolution" })).toHaveAttribute("href", "/projects/proj-001/skill-evolution");
    expect(screen.getByRole("link", { name: "Work Runs" })).toHaveAttribute("href", "/projects/proj-001/work-runs");
    expect(screen.getByRole("link", { name: "Audit" })).toHaveAttribute("href", "/audit?scope=project&projectId=proj-001");
  });

  it("keeps the grouped console navigation non-sticky below the desktop breakpoint", () => {
    render(<ProjectWorkspaceTabs projectId="proj-001" />);

    expect(screen.getByRole("navigation", { name: "Project console navigation" })).toHaveClass("lg:sticky");
    expect(screen.getByRole("navigation", { name: "Project console navigation" })).not.toHaveClass("sticky");
  });


  it("hides runtime mutation tabs for archived projects", () => {
    render(<ProjectWorkspaceTabs projectId="proj-001" projectStatus="archived" />);

    expect(screen.getByRole("link", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Runs" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Configuration" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Local Chat" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Skill Evolution" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Work Runs" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Audit" })).not.toBeInTheDocument();
    expect(screen.queryByText("Govern")).not.toBeInTheDocument();
  });
});
