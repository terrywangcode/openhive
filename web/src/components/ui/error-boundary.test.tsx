import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DashboardErrorBoundary } from "./error-boundary";

function ProblemChild({ shouldThrow }: { shouldThrow: boolean }) {
  if (shouldThrow) {
    throw new Error("boom");
  }

  return <div>Recovered content</div>;
}

describe("DashboardErrorBoundary", () => {
  it("renders the fallback empty state when a child throws", () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);

    render(
      <DashboardErrorBoundary
        title="Section unavailable"
        description="Something went wrong inside the widget."
      >
        <ProblemChild shouldThrow />
      </DashboardErrorBoundary>,
    );

    expect(screen.getByText("Section unavailable")).toBeInTheDocument();
    expect(screen.getByText("Something went wrong inside the widget.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();

    consoleError.mockRestore();
  });

  it("resets the fallback when the reset key changes", () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const { rerender } = render(
      <DashboardErrorBoundary resetKey="first">
        <ProblemChild shouldThrow />
      </DashboardErrorBoundary>,
    );

    rerender(
      <DashboardErrorBoundary resetKey="second">
        <ProblemChild shouldThrow={false} />
      </DashboardErrorBoundary>,
    );

    expect(screen.getByText("Recovered content")).toBeInTheDocument();
    consoleError.mockRestore();
  });
});
