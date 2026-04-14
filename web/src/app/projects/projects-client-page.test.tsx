import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ProjectsFirstRunWelcome } from "./projects-client-page";

describe("ProjectsFirstRunWelcome", () => {
  it("explains the sample path through templates, operations, and governance", () => {
    render(
      <ProjectsFirstRunWelcome
        onOpenSample={vi.fn()}
        onCreateProject={vi.fn()}
      />,
    );

    expect(screen.getByText("First-run path")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Start with a guided sample workspace" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Template-led entry" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Operational walkthrough" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Governed review" })).toBeInTheDocument();
  });

  it("wires the sample and real-project actions separately", async () => {
    const onOpenSample = vi.fn();
    const onCreateProject = vi.fn();

    render(
      <ProjectsFirstRunWelcome
        onOpenSample={onOpenSample}
        onCreateProject={onCreateProject}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Open guided sample" }));
    await userEvent.click(screen.getByRole("button", { name: "Create a real project" }));

    expect(onOpenSample).toHaveBeenCalledTimes(1);
    expect(onCreateProject).toHaveBeenCalledTimes(1);
  });
});
