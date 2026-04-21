import { describe, expect, it } from "vitest";
import {
  isLanguagePreferenceDirty,
  isPasswordFormDirty,
  shouldShowPasswordForm,
} from "./state";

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
