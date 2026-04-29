import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PageHeader } from "./page-header";

describe("PageHeader", () => {
  it("renders kicker, title, subtitle, and actions", () => {
    render(
      <PageHeader
        kicker="Operations"
        title="Usage Overview"
        subtitle="Cross-project token usage for projects you can access."
        actions={<button type="button">Export</button>}
      />,
    );

    expect(screen.getByText("Operations")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Usage Overview" })).toBeInTheDocument();
    expect(screen.getByText("Cross-project token usage for projects you can access.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export" })).toBeInTheDocument();
  });

  it("applies custom action wrapper classes for page-specific mobile layouts", () => {
    render(
      <PageHeader
        title="Admin"
        actionsClassName="w-full justify-between sm:w-auto"
        actions={<button type="button">Refresh</button>}
      />,
    );

    expect(screen.getByRole("button", { name: "Refresh" }).parentElement).toHaveClass("w-full");
    expect(screen.getByRole("button", { name: "Refresh" }).parentElement).toHaveClass("justify-between");
    expect(screen.getByRole("button", { name: "Refresh" }).parentElement).toHaveClass("sm:w-auto");
  });

  it("keeps the page heading visible when shell context is present", () => {
    render(
      <PageHeader
        title="Projects"
        subtitle="Create and inspect projects."
        shellContextVisible
        actions={<button type="button">New Project</button>}
      />,
    );

    expect(screen.getByRole("heading", { name: "Projects" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Projects" })).not.toHaveClass("sr-only");
    expect(screen.getByText("Create and inspect projects.")).toBeVisible();
    expect(screen.getByRole("button", { name: "New Project" })).toBeInTheDocument();
  });
});
