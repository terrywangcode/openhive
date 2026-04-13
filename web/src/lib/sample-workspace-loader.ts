import {
  buildSampleWorkspace,
  SAMPLE_PROJECT_ID,
} from "@/lib/sample-workspace";
import type { SampleWorkspaceLanguageCode } from "@/lib/i18n/sample-workspace-catalogs";
import type { SampleWorkspaceFixture } from "@/lib/sample-workspace-types";

export function isSampleProjectId(projectId: string): boolean {
  return projectId === SAMPLE_PROJECT_ID;
}

// Narrative-only fields stay local here until the sample proves durable enough
// to justify a shared API or seeded backend contract.
export function loadSampleWorkspace(
  projectId: string,
  language: SampleWorkspaceLanguageCode = "en",
): SampleWorkspaceFixture | null {
  if (!isSampleProjectId(projectId)) {
    return null;
  }

  return buildSampleWorkspace(language);
}
