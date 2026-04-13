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
  it("renders the prototype-style workspace context without the deprecated dashboard link", () => {
    render(
      <PlatformAppbar
        routeContext={{
          label: "Projects",
          subtitle: "Create project workspaces, monitor setup status, and open project-specific modules.",
        }}
        user={pmUser}
        isLoading={false}
        onLogout={vi.fn(async () => undefined)}
      />,
    );

    expect(screen.getByText("Personal")).toBeInTheDocument();
    expect(screen.getByText("OpenHive Platform")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Dashboard" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "API Docs" })).not.toBeInTheDocument();
    expect(screen.getByText("TW")).toBeInTheDocument();
  });
});
