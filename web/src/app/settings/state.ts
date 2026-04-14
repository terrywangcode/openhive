import type { DashboardLanguagePreference } from "@/lib/dashboard-language";

export function isPasswordFormDirty(currentPassword: string, newPassword: string, confirmPassword: string) {
  return currentPassword.length > 0 || newPassword.length > 0 || confirmPassword.length > 0;
}

export function isLanguagePreferenceDirty(
  currentPreference: DashboardLanguagePreference,
  savedPreference: DashboardLanguagePreference,
) {
  return currentPreference !== savedPreference;
}
