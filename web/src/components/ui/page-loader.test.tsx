import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PageLoader } from "./page-loader";

describe("PageLoader", () => {
  it("renders the shared loading headline and description", () => {
    render(
      <PageLoader
        title="Loading audit records"
        description="Preparing the latest review history for this page."
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent("Loading audit records");
    expect(screen.getByText("Preparing the latest review history for this page.")).toBeInTheDocument();
  });
});
