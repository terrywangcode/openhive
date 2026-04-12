import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { EmptyState } from "./empty-state";

describe("EmptyState", () => {
  it("renders title, description, and optional action content", () => {
    render(
      <EmptyState
        title="No matching changes"
        description="Try widening the filters."
        actions={<button type="button">Reset filters</button>}
      />,
    );

    expect(screen.getByText("No matching changes")).toBeInTheDocument();
    expect(screen.getByText("Try widening the filters.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reset filters" })).toBeInTheDocument();
  });
});
