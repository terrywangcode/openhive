import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { DashboardConsoleMap } from "./dashboard-console-map";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";

function renderConsoleMap(props: { currentPath: string; isAdmin?: boolean }) {
  return render(
    <DashboardLanguageProvider>
      <DashboardConsoleMap {...props} />
    </DashboardLanguageProvider>,
  );
}

describe("DashboardConsoleMap", () => {
  it("keeps primary console surfaces visible for non-admin users and marks the current module", () => {
    renderConsoleMap({ currentPath: "/usage" });

    expect(screen.getByText("Console map")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Projects", level: 3 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Monitoring", level: 3 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Audit", level: 3 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Account", level: 3 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Extensions", level: 3 })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Admin", level: 3 })).not.toBeInTheDocument();

    expect(screen.getByText("Current surface")).toBeInTheDocument();
    const openHrefs = screen.getAllByRole("link", { name: "Open" }).map((link) => link.getAttribute("href"));
    expect(openHrefs).toContain("/projects");
    expect(openHrefs).not.toContain("/usage");
  });

  it("includes admin navigation when the viewer can access platform controls", () => {
    renderConsoleMap({ currentPath: "/admin", isAdmin: true });

    expect(screen.getByRole("heading", { name: "Admin", level: 3 })).toBeInTheDocument();
    const openHrefs = screen.getAllByRole("link", { name: "Open" }).map((link) => link.getAttribute("href"));
    expect(openHrefs).not.toContain("/admin");
  });
});
