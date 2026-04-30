import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PlatformAppbar } from "./platform-appbar";
import type { CurrentUser } from "@/types/api";

const pmUser: CurrentUser = {
  username: "terry.wong",
  role: "pm",
  projects: ["proj-001"],
};

describe("PlatformAppbar", () => {
  it("renders account controls without placeholder workspace text", () => {
    render(
      <PlatformAppbar
        routeContext={{
          label: "Projects",
          subtitle: "Create project workspaces, monitor setup status, and open project-specific modules.",
          projectId: "proj-001",
          projectHref: "/projects/proj-001",
        }}
        user={pmUser}
        isLoading={false}
        onLogout={vi.fn(async () => undefined)}
      />,
    );

    expect(screen.getByTestId("platform-appbar")).toHaveClass("md:hidden");
    expect(screen.queryByText("Personal")).not.toBeInTheDocument();
    expect(screen.queryByText("OpenHive Platform")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Dashboard" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "API Docs" })).not.toBeInTheDocument();
    expect(screen.queryByText("Current section")).not.toBeInTheDocument();
    expect(screen.queryByText("Projects")).not.toBeInTheDocument();
    expect(screen.queryByText("Overview")).not.toBeInTheDocument();
    expect(screen.queryByText("Settings")).not.toBeInTheDocument();
    expect(screen.getByText("TW")).toBeInTheDocument();
    expect(screen.queryByText("Current project")).not.toBeInTheDocument();
    expect(screen.queryByText("proj-001")).not.toBeInTheDocument();
  });
});
