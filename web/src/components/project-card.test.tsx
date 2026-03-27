import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { ProjectCard } from "./project-card";
import type { ProjectSummary } from "@/types/api";

// next/link renders an <a> in jsdom
const baseProject: ProjectSummary = {
  project_id: "proj-abc",
  project_name: "Xiaomi Auto",
  status: "active",
  pm_user_id: "user-1",
  keeper_status: "active",
  scout_count: 3,
  forager_status: "running",
  today_negative_count: 5,
  pending_feedback_count: 2,
  created_at: "2024-01-15T08:00:00Z",
};

describe("ProjectCard", () => {
  it("renders project name", () => {
    render(<ProjectCard project={baseProject} />);
    expect(screen.getByText("Xiaomi Auto")).toBeInTheDocument();
  });

  it("renders status badge", () => {
    render(<ProjectCard project={baseProject} />);
    expect(screen.getByText("active")).toBeInTheDocument();
  });

  it("renders scout count", () => {
    render(<ProjectCard project={baseProject} />);
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("Scouts")).toBeInTheDocument();
  });

  it("renders today negative count", () => {
    render(<ProjectCard project={baseProject} />);
    expect(screen.getByText("5")).toBeInTheDocument();
    expect(screen.getByText("Negative today")).toBeInTheDocument();
  });

  it("renders pending feedback count", () => {
    render(<ProjectCard project={baseProject} />);
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(screen.getByText("Pending feedback")).toBeInTheDocument();
  });

  it("links to the project detail page", () => {
    render(<ProjectCard project={baseProject} />);
    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("href", "/projects/proj-abc");
  });

  it("renders paused project with yellow badge", () => {
    const paused: ProjectSummary = { ...baseProject, status: "paused" };
    render(<ProjectCard project={paused} />);
    const badge = screen.getByText("paused");
    expect(badge.className).toContain("yellow");
  });

  it("renders archived project with gray badge", () => {
    const archived: ProjectSummary = { ...baseProject, status: "archived" };
    render(<ProjectCard project={archived} />);
    const badge = screen.getByText("archived");
    expect(badge.className).toContain("gray");
  });

  it("renders created date", () => {
    render(<ProjectCard project={baseProject} />);
    // The date string includes "Created" prefix
    expect(screen.getByText(/Created/)).toBeInTheDocument();
  });

  it("renders PM user id alongside created date", () => {
    render(<ProjectCard project={baseProject} />);
    // Footer shows "Created <date> · PM: user-1"
    expect(screen.getByText(/PM: user-1/)).toBeInTheDocument();
  });
});
