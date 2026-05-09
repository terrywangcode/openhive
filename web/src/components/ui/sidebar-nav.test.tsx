import { render, screen, within } from "@testing-library/react";
import type { ComponentProps } from "react";
import { describe, expect, it, vi } from "vitest";
import { getDashboardNavSections } from "@/components/navbar";
import type { CurrentUser } from "@/types/api";
import { SidebarNav } from "./sidebar-nav";

const pmUser: CurrentUser = {
  username: "pm-user",
  role: "pm",
  projects: ["proj-001"],
};

function renderSidebar({
  pathname = "/projects",
  routeContext = {
    label: "Projects",
    subtitle: "Create project workspaces, monitor setup status, and open project-specific modules.",
  },
  isCollapsed = false,
}: {
  pathname?: string;
  routeContext?: ComponentProps<typeof SidebarNav>["routeContext"];
  isCollapsed?: boolean;
} = {}) {
  return render(
    <SidebarNav
      sections={getDashboardNavSections(pmUser)}
      pathname={pathname}
      user={pmUser}
      routeContext={routeContext}
      isCollapsed={isCollapsed}
      isLoading={false}
      onToggleCollapsed={vi.fn()}
      onLogout={vi.fn(async () => undefined)}
    />,
  );
}

describe("SidebarNav", () => {
  it("renders the prototype-aligned brand block and section labels", () => {
    renderSidebar();

    const sidebar = screen.getByTestId("sidebar-nav");
    expect(within(sidebar).getByText("OpenHive")).toBeInTheDocument();
    expect(within(sidebar).queryByText("v2.1")).not.toBeInTheDocument();
    expect(within(sidebar).getByText("Operate")).toBeInTheDocument();
    expect(within(sidebar).getByText("Manage")).toBeInTheDocument();
    expect(within(sidebar).getByText("1")).toBeInTheDocument();
    expect(within(sidebar).getByText("Extensions")).toBeInTheDocument();
    expect(within(sidebar).getByText("Monitoring")).toBeInTheDocument();
    expect(within(sidebar).getAllByText("Account").length).toBeGreaterThan(0);
    expect(within(sidebar).queryByText("Aligned modules")).not.toBeInTheDocument();
  });

  it("uses the laptop-friendly breakpoint for expanded desktop labels and the collapse toggle", () => {
    renderSidebar();

    const sidebar = screen.getByTestId("sidebar-nav");
    const label = within(sidebar).getAllByText("Projects").at(-1);
    expect(label).toBeTruthy();
    expect(label).toHaveClass("lg:inline");
    expect(label).not.toHaveClass("xl:inline");
    expect(within(sidebar).getByRole("button", { name: "Collapse sidebar" })).toHaveClass("lg:grid");
  });

  it("hides the desktop navigation scrollbar without disabling vertical scroll", () => {
    renderSidebar();

    const nav = screen.getByLabelText("Dashboard navigation");
    expect(nav).toHaveClass("overflow-y-auto");
    expect(nav).toHaveClass("dashboard-scrollbar-hidden");
  });

  it("wraps mobile navigation chips instead of relying on horizontal scrolling", () => {
    renderSidebar();

    const mobileNav = screen.getByTestId("mobile-dashboard-nav");
    expect(mobileNav).not.toHaveClass("overflow-x-auto");
    expect(mobileNav.firstElementChild).toHaveClass("flex-wrap");
    expect(within(mobileNav).getByText("More")).toBeInTheDocument();
    expect(within(mobileNav).getByRole("link", { name: "Projects" })).toBeInTheDocument();
    expect(within(mobileNav).getByRole("link", { name: "Monitoring" })).toBeInTheDocument();
    expect(within(mobileNav).getByRole("link", { name: "Audit" })).toBeInTheDocument();
  });

  it("promotes the active secondary section before the mobile more menu", () => {
    renderSidebar({
      pathname: "/extensions",
      routeContext: {
        label: "Extensions",
        subtitle: "Browse installed and available extensions.",
      },
    });

    const mobileNav = screen.getByTestId("mobile-dashboard-nav");
    expect(within(mobileNav).getByRole("link", { name: "Extensions" })).toBeInTheDocument();
    expect(within(mobileNav).getByText("More")).toBeInTheDocument();
  });

  it("does not render a duplicate current-project card inside the sidebar", () => {
    renderSidebar({
      pathname: "/projects/proj-001/runs",
      routeContext: {
        label: "Runs",
        subtitle: "Inspect project runs, token totals, and linked trace details from one console view.",
        parentLabel: "Projects",
        parentHref: "/projects",
        projectId: "proj-001",
        projectHref: "/projects/proj-001",
      },
    });

    const sidebar = screen.getByTestId("sidebar-nav");
    expect(within(sidebar).queryByText("Current project")).not.toBeInTheDocument();
    expect(within(sidebar).queryByText("proj-001")).not.toBeInTheDocument();
  });

  it("anchors desktop account controls in the sidebar footer", () => {
    renderSidebar();

    const sidebar = screen.getByTestId("sidebar-nav");
    expect(within(sidebar).getAllByText("pm-user").length).toBeGreaterThan(0);
    expect(within(sidebar).getAllByText("PM").length).toBeGreaterThan(0);
    expect(within(sidebar).getAllByRole("button", { name: "Sign out" }).length).toBeGreaterThan(0);
  });

  it("keeps collapsed account access next to the sidebar rail", () => {
    renderSidebar({ isCollapsed: true });

    const sidebar = screen.getByTestId("sidebar-nav");
    expect(sidebar).toHaveAttribute("data-sidebar-collapsed", "true");
    expect(within(sidebar).getAllByLabelText("Account").length).toBeGreaterThan(0);
    expect(within(sidebar).getByText("PU")).toBeInTheDocument();
    expect(within(sidebar).getByText("pm-user")).toBeInTheDocument();
  });
});
