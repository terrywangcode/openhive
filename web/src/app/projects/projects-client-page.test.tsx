import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { PlatformHealth } from "@/types/api";
import { ProjectsFirstRunWelcome, ProjectsPlatformSummary } from "./projects-client-page";

const HEALTHY_PLATFORM: PlatformHealth = {
  status: "ok",
  db: "healthy",
  agents: { active: 6 },
};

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

  it("promotes first-run actions to full-width buttons on smaller screens", () => {
    render(
      <ProjectsFirstRunWelcome
        onOpenSample={vi.fn()}
        onCreateProject={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: "Open guided sample" })).toHaveClass("w-full");
    expect(screen.getByRole("button", { name: "Open guided sample" })).toHaveClass("justify-center");
    expect(screen.getByRole("button", { name: "Create a real project" })).toHaveClass("w-full");
    expect(screen.getByRole("button", { name: "Create a real project" })).toHaveClass("sm:w-auto");
  });
});

describe("ProjectsPlatformSummary", () => {
  it("renders the platform health strip with compact status pills", () => {
    render(
      <ProjectsPlatformSummary
        health={HEALTHY_PLATFORM}
        projectCount={8}
        activeProjectCount={5}
        activeAgentCount={6}
        attentionCount={2}
      />,
    );

    expect(screen.getByText("Platform status")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Current health" })).toBeInTheDocument();
    expect(screen.getByText("Healthy")).toBeInTheDocument();
    expect(screen.getByText("5 active")).toBeInTheDocument();
    expect(screen.getByText("2 need attention")).toBeInTheDocument();
    expect(screen.getByText("DB")).toBeInTheDocument();
    expect(screen.getByText("6")).toBeInTheDocument();
    expect(screen.getByText("8")).toBeInTheDocument();
  });

  it("switches to the warning treatment when the platform needs review", () => {
    render(
      <ProjectsPlatformSummary
        health={{ ...HEALTHY_PLATFORM, status: "degraded", db: "degraded" }}
        projectCount={3}
        activeProjectCount={2}
        activeAgentCount={4}
        attentionCount={1}
      />,
    );

    expect(screen.getAllByText("Needs review")).toHaveLength(2);
    expect(screen.getByText("degraded")).toBeInTheDocument();
  });
});
