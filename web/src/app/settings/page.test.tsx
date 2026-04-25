import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import {
  isLanguagePreferenceDirty,
  isPasswordFormDirty,
  shouldShowPasswordForm,
} from "./state";
import { AccessibleProjectLinks } from "./accessible-project-links";

describe("settings action state helpers", () => {
  it("treats the password form as pristine when all fields are empty", () => {
    expect(isPasswordFormDirty("", "", "")).toBe(false);
  });

  it("treats the password form as dirty once any field has input", () => {
    expect(isPasswordFormDirty("current", "", "")).toBe(true);
    expect(isPasswordFormDirty("", "next", "")).toBe(true);
    expect(isPasswordFormDirty("", "", "confirm")).toBe(true);
  });

  it("treats language preference as dirty only when it differs from the saved value", () => {
    expect(isLanguagePreferenceDirty("system", "system")).toBe(false);
    expect(isLanguagePreferenceDirty("zh-CN", "system")).toBe(true);
    expect(isLanguagePreferenceDirty("en", "zh-CN")).toBe(true);
  });

  it("shows the password form when expanded, dirty, or displaying helper text", () => {
    expect(shouldShowPasswordForm(false, false, false)).toBe(false);
    expect(shouldShowPasswordForm(true, false, false)).toBe(true);
    expect(shouldShowPasswordForm(false, true, false)).toBe(true);
    expect(shouldShowPasswordForm(false, false, true)).toBe(true);
  });
});

describe("AccessibleProjectLinks", () => {
  it("renders direct links into each accessible project console", () => {
    render(
      <DashboardLanguageProvider>
        <AccessibleProjectLinks projectIds={["proj-alpha", "proj-beta"]} />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByRole("link", { name: "proj-alpha" })).toHaveAttribute("href", "/projects/proj-alpha");
    expect(screen.getByRole("link", { name: "proj-alpha" })).toHaveClass("break-all");
    expect(screen.getByRole("link", { name: "proj-beta" })).toHaveAttribute("href", "/projects/proj-beta");
  });

  it("renders an inline empty state when no project workspaces are available", () => {
    render(
      <DashboardLanguageProvider>
        <AccessibleProjectLinks projectIds={[]} />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByText("No project workspaces")).toBeInTheDocument();
    expect(screen.getByText("Project consoles appear here after access is granted.")).toBeInTheDocument();
  });
});
