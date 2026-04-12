import type {
  AIProfileDefinition,
  EffectiveAgentAISettings,
} from "@/types/api";

export const AI_SOURCE_LABELS: Record<EffectiveAgentAISettings["effective_source"], string> = {
  task_explicit_model: "Task explicit model",
  agent_override: "Agent override",
  group_scout_override: "Group Scout override",
  project_role_override: "Project role override",
  project_default: "Project default",
  platform_role_default: "Platform role default",
  platform_default: "Platform default",
};

export const AI_ROLE_LABELS = {
  queen: "Queen",
  keeper: "Keeper",
  scout: "Scout",
  worker: "Worker",
  forager: "Forager",
} as const;

export function buildProfileOptions(profiles: Record<string, AIProfileDefinition>): Array<{ value: string; label: string }> {
  return Object.entries(profiles)
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([name, profile]) => ({
      value: name,
      label: `${name} - ${profile.model}`,
    }));
}

export function buildOverrideOptions(
  profiles: Record<string, AIProfileDefinition>,
  inheritLabel = "Inherit",
): Array<{ value: string; label: string }> {
  return [{ value: "", label: inheritLabel }, ...buildProfileOptions(profiles)];
}

export function summarizeProfile(profileName: string, profile: AIProfileDefinition): string {
  const provider = profile.provider ? ` via ${profile.provider}` : "";
  return `${profileName} maps to ${profile.model}${provider}`;
}

export function formatAiSourceLabel(source: EffectiveAgentAISettings["effective_source"]): string {
  return AI_SOURCE_LABELS[source] ?? source;
}
