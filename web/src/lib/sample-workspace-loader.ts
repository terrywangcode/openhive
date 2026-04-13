import { SAMPLE_PROJECT_ID, SAMPLE_WORKSPACE } from "@/lib/sample-workspace";
import type { SampleWorkspaceFixture } from "@/lib/sample-workspace-types";

function cloneSampleWorkspace<T>(value: T): T {
  return structuredClone(value);
}

export function isSampleProjectId(projectId: string): boolean {
  return projectId === SAMPLE_PROJECT_ID;
}

// Narrative-only fields stay local here until the sample proves durable enough
// to justify a shared API or seeded backend contract.
export function loadSampleWorkspace(projectId: string): SampleWorkspaceFixture | null {
  if (!isSampleProjectId(projectId)) {
    return null;
  }

  return cloneSampleWorkspace(SAMPLE_WORKSPACE);
}
