import { describe, expect, it } from "vitest";
import {
  getDashboardNavSections,
  getRouteContext,
  isAuthenticationRoute,
} from "./navbar";
import type { CurrentUser } from "@/types/api";

const pmUser: CurrentUser = {
  username: "pm-user",
  role: "pm",
  projects: ["proj-001"],
};

const adminUser: CurrentUser = {
  username: "admin",
  role: "admin",
  projects: ["proj-001"],
};

describe("dashboard navigation helpers", () => {
  it("keeps the primary shell aligned to the prototype navigation groups", () => {
    const sections = getDashboardNavSections(pmUser);
    const sectionLabels = sections.map((section) => section.label);
    const labels = sections.flatMap((section) => section.items.map((item) => item.label));

    expect(sectionLabels).toEqual(["Operate", "Manage"]);
    expect(labels).not.toContain("Admin");
    expect(labels).toContain("Extensions");
  });

  it("shows the admin navigation item for admins", () => {
    const sections = getDashboardNavSections(adminUser);
    const labels = sections.flatMap((section) => section.items.map((item) => item.label));

    expect(labels).toContain("Admin");
  });

  it("keeps login and activation routes outside the authenticated shell", () => {
    expect(isAuthenticationRoute("/login")).toBe(true);
    expect(isAuthenticationRoute("/activate")).toBe(true);
    expect(isAuthenticationRoute("/activate/token/preview")).toBe(true);
    expect(isAuthenticationRoute("/projects")).toBe(false);
  });

  it("returns local chat context for project local chat routes", () => {
    expect(getRouteContext("/projects/proj-001/local-chat")).toEqual({
      label: "Local Chat",
      subtitle: "Zero-dependency Keeper and Scout collaboration inside the dashboard.",
    });
  });

  it("falls back to the shared project workspace context for other nested project routes", () => {
    expect(getRouteContext("/projects/proj-001/runs/run-001")).toEqual({
      label: "Project Workspace",
      subtitle: "Project agents, sessions, prompt review, runs, and setup flows.",
    });
  });

  it("translates shared navigation and route context labels when the dashboard language changes", () => {
    const sections = getDashboardNavSections(pmUser, "zh-CN");

    expect(sections.map((section) => section.label)).toEqual(["运营", "管理"]);
    expect(sections[0]?.items.map((item) => item.label)).toContain("项目");
    expect(getRouteContext("/settings", "zh-CN")).toEqual({
      label: "设置",
      subtitle: "管理账户级偏好与安全默认值。",
    });
  });
});
