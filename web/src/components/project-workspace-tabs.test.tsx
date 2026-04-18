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
  });

  it("keeps the tab strip non-sticky below the desktop breakpoint", () => {
    render(<ProjectWorkspaceTabs projectId="proj-001" />);

    expect(screen.getByRole("navigation", { name: "Project workspace sections" })).toHaveClass("lg:sticky");
    expect(screen.getByRole("navigation", { name: "Project workspace sections" })).not.toHaveClass("sticky");
  });
});
