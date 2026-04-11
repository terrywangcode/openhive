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
});
