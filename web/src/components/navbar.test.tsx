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
    expect(labels).not.toContain("Users & Access");
    expect(labels).toContain("Extensions");
  });

  it("shows the focused admin navigation module entries for admins", () => {
    const sections = getDashboardNavSections(adminUser);
    const sectionLabels = sections.map((section) => section.label);
    const labels = sections.flatMap((section) => section.items.map((item) => item.label));

    expect(sectionLabels).toEqual(["Operate", "Manage", "Admin"]);
    expect(labels).toContain("Admin Overview");
    expect(labels).toContain("Users & Access");
    expect(labels).toContain("Platform Ops");
    expect(labels).toContain("AI Governance");
  });

  it("matches the correct admin route item for each focused admin module", () => {
    const sections = getDashboardNavSections(adminUser);
    const adminItems = sections.find((section) => section.label === "Admin")?.items ?? [];

    expect(adminItems.find((item) => item.href === "/admin/access")?.match("/admin/access")).toBe(true);
    expect(adminItems.find((item) => item.href === "/admin/platform")?.match("/admin/platform")).toBe(true);
    expect(adminItems.find((item) => item.href === "/admin/ai")?.match("/admin/ai")).toBe(true);
    expect(adminItems.find((item) => item.href === "/admin")?.match("/admin/platform")).toBe(false);
  });

  it("returns focused route context for admin child routes", () => {
    expect(getRouteContext("/admin/access")).toEqual({
      label: "Users & Access",
      subtitle: "Manage platform access, user activation, and account lifecycle.",
      parentLabel: "Admin Overview",
      parentHref: "/admin",
    });

    expect(getRouteContext("/admin/platform")).toEqual({
      label: "Platform Ops",
      subtitle: "Monitor Queen, clean up runtime state, and move into platform audit from one operational surface.",
      parentLabel: "Admin Overview",
      parentHref: "/admin",
    });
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
      subtitle: "Run Keeper and Scout conversations inside the dashboard before enabling connected channels.",
      parentLabel: "Projects",
      parentHref: "/projects",
      projectId: "proj-001",
      projectHref: "/projects/proj-001",
    });
  });

  it("treats the project landing page as the overview module", () => {
    expect(getRouteContext("/projects/proj-001")).toEqual({
      label: "proj-001",
      subtitle: "Operate, monitor, govern, and configure this project from one console overview.",
      parentLabel: "Projects",
      parentHref: "/projects",
      projectId: "proj-001",
      projectHref: "/projects/proj-001",
    });
  });

  it("falls back to the shared project workspace context for other nested project routes", () => {
    expect(getRouteContext("/projects/proj-001/runs/run-001")).toEqual({
      label: "Runs",
      subtitle: "Inspect project runs, token totals, and linked trace details from one console view.",
      parentLabel: "Projects",
      parentHref: "/projects",
      projectId: "proj-001",
      projectHref: "/projects/proj-001",
    });
  });

  it("returns product route context for governance aliases and compatibility routes", () => {
    const baseContext = {
      parentLabel: "Projects",
      parentHref: "/projects",
      projectId: "proj-001",
      projectHref: "/projects/proj-001",
    };

    expect(getRouteContext("/projects/proj-001/action-inbox")).toEqual({
      label: "Action Inbox",
      subtitle: "Review evidence-backed proposed actions, approve safe execution, and track outcomes.",
      ...baseContext,
    });
    expect(getRouteContext("/projects/proj-001/exceptions")).toEqual({
      label: "Action Inbox",
      subtitle: "Review evidence-backed proposed actions, approve safe execution, and track outcomes.",
      ...baseContext,
    });
    expect(getRouteContext("/projects/proj-001/skill-evolution")).toEqual({
      label: "Skill Evolution",
      subtitle: "Review prompt, skill, and behavior evolution candidates with evidence from one project view.",
      ...baseContext,
    });
    expect(getRouteContext("/projects/proj-001/work-runs")).toEqual({
      label: "Work Runs",
      subtitle: "Inspect sandbox-backed Work Runs, review generated artifacts and evidence, and approve or reject follow-up from one project workspace.",
      ...baseContext,
    });
  });

  it("translates shared navigation and route context labels when the dashboard language changes", () => {
    const sections = getDashboardNavSections(pmUser, "zh-CN");

    expect(sections.map((section) => section.label)).toEqual(["运营", "配置"]);
    expect(sections[0]?.items.map((item) => item.label)).toContain("项目");
    expect(getRouteContext("/settings", "zh-CN")).toEqual({
      label: "账户",
      subtitle: "管理账户语言、密码和控制台偏好。",
    });
  });

  it("translates admin child route context labels when the dashboard language changes", () => {
    expect(getRouteContext("/admin/ai", "zh-CN")).toEqual({
      label: "AI 治理",
      subtitle: "管理平台级 AI 配置档、供应商状态和已批准模型可用性。",
      parentLabel: "管理总览",
      parentHref: "/admin",
    });
  });

  it("uses distinct Chinese labels for self-service configuration and admin controls", () => {
    const sections = getDashboardNavSections(adminUser, "zh-CN");

    expect(sections.map((section) => section.label)).toEqual(["运营", "配置", "平台管理"]);
    expect(sections.flatMap((section) => section.items.map((item) => item.label))).toContain("管理总览");
  });
});
