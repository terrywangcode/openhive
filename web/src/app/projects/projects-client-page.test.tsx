import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { PlatformHealth, ProjectSummary } from "@/types/api";
import {
  ProjectsFirstRunWelcome,
  ProjectsPlatformSummary,
  ProjectsSetupGuide,
  shouldShowProjectsSetupGuide,
} from "./projects-client-page";

const HEALTHY_PLATFORM: PlatformHealth = {
  status: "ok",
  db: "healthy",
  agents: { active: 6 },
};

function makeProjectSummary(overrides: Partial<ProjectSummary> = {}): ProjectSummary {
  return {
    project_id: "project-1",
    project_name: "Release Sentinel",
    status: "active",
    pm_user_id: "pm-1",
    keeper_status: "idle",
    scout_count: 0,
    pipeline_status: "stopped",
    today_signal_count: 0,
    pending_signal_count: 0,
    created_at: "2026-04-20T10:00:00.000Z",
    ...overrides,
  };
}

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
        health={{ ...HEALTHY_PLATFORM, status: "degraded", db: "unreachable" }}
        projectCount={3}
        activeProjectCount={2}
        activeAgentCount={4}
        attentionCount={1}
      />,
    );

    expect(screen.getAllByText("Needs review")).toHaveLength(2);
    expect(screen.getByText("unreachable")).toBeInTheDocument();
  });
});

describe("ProjectsSetupGuide", () => {
  it("stays compact until the operator expands the steps", async () => {
    const onToggleExpanded = vi.fn();
    const onDismiss = vi.fn();

    render(
      <ProjectsSetupGuide
        projectsNeedingSetupCount={2}
        isExpanded={false}
        onToggleExpanded={onToggleExpanded}
        onDismiss={onDismiss}
      />,
    );

    expect(screen.getByText("Setup checklist")).toBeInTheDocument();
    expect(screen.getByText("2 projects still need setup")).toBeInTheDocument();
    expect(screen.queryByText("Confirm project basics")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Show steps" }));
    await userEvent.click(screen.getByRole("button", { name: "Hide guide" }));

    expect(onToggleExpanded).toHaveBeenCalledTimes(1);
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it("renders the checklist steps when expanded", () => {
    render(
      <ProjectsSetupGuide
        projectsNeedingSetupCount={1}
        isExpanded
        onToggleExpanded={vi.fn()}
        onDismiss={vi.fn()}
      />,
    );

    expect(screen.getByText("1 project still needs setup")).toBeInTheDocument();
    expect(screen.getByText("Confirm project basics")).toBeInTheDocument();
    expect(screen.getByText("Configure channels")).toBeInTheDocument();
    expect(screen.getByText("Pair Keeper")).toBeInTheDocument();
  });
});

describe("shouldShowProjectsSetupGuide", () => {
  it("shows the guide when at least one project still needs setup", () => {
    expect(shouldShowProjectsSetupGuide([makeProjectSummary()], null)).toBe(true);
  });

  it("hides the guide when every project is already operational", () => {
    expect(
      shouldShowProjectsSetupGuide(
        [
          makeProjectSummary({
            project_id: "project-ready",
            keeper_status: "active",
          }),
        ],
        null,
      ),
    ).toBe(false);
  });

  it("keeps the guide hidden only until a newer project appears", () => {
    const olderProject = makeProjectSummary({ created_at: "2026-04-20T10:00:00.000Z" });
    const newerProject = makeProjectSummary({
      project_id: "project-2",
      created_at: "2026-04-21T10:00:00.000Z",
    });

    expect(
      shouldShowProjectsSetupGuide([olderProject], "2026-04-20T10:00:00.000Z"),
    ).toBe(false);
    expect(
      shouldShowProjectsSetupGuide([newerProject, olderProject], "2026-04-20T10:00:00.000Z"),
    ).toBe(true);
  });
});
