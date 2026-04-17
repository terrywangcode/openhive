import type {
  AIProfileDefinition,
  EffectiveAgentAISettings,
} from "@/types/api";
import type {
  DashboardTranslationKey,
  DashboardTranslationValues,
} from "@/lib/dashboard-language";

type AiSettingsTranslator = (key: DashboardTranslationKey, values?: DashboardTranslationValues) => string;

const AI_SOURCE_LABEL_KEYS = {
  task_explicit_model: "aiSettings.source.taskExplicitModel",
  agent_override: "aiSettings.source.agentOverride",
  group_scout_override: "aiSettings.source.groupScoutOverride",
  project_role_override: "aiSettings.source.projectRoleOverride",
  project_default: "aiSettings.source.projectDefault",
  platform_role_default: "aiSettings.source.platformRoleDefault",
  platform_default: "aiSettings.source.platformDefault",
} as const satisfies Record<EffectiveAgentAISettings["effective_source"], DashboardTranslationKey>;

const AI_SOURCE_LABEL_FALLBACKS: Record<EffectiveAgentAISettings["effective_source"], string> = {
  task_explicit_model: "Task explicit model",
  agent_override: "Agent override",
  group_scout_override: "Group Scout override",
  project_role_override: "Project role override",
  project_default: "Project default",
  platform_role_default: "Platform role default",
  platform_default: "Platform default",
};

const AI_ROLE_LABEL_KEYS = {
  queen: "aiSettings.role.queen",
  keeper: "aiSettings.role.keeper",
  scout: "aiSettings.role.scout",
  worker: "aiSettings.role.worker",
  forager: "aiSettings.role.forager",
} as const;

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
      label: buildProfileOptionLabel(name, profile),
    }));
}

export function buildOverrideOptions(
  profiles: Record<string, AIProfileDefinition>,
  inheritLabel = "Inherit",
): Array<{ value: string; label: string }> {
  return [{ value: "", label: inheritLabel }, ...buildProfileOptions(profiles)];
}

export function buildOverrideOptionsWithTranslator(
  profiles: Record<string, AIProfileDefinition>,
  inheritLabel: string,
  t?: AiSettingsTranslator,
): Array<{ value: string; label: string }> {
  return [{ value: "", label: inheritLabel }, ...buildProfileOptionsWithTranslator(profiles, t)];
}

export function summarizeProfile(profileName: string, profile: AIProfileDefinition): string {
  return summarizeProfileWithTranslator(profileName, profile);
}

export function formatAiSourceLabel(source: EffectiveAgentAISettings["effective_source"]): string {
  return AI_SOURCE_LABEL_FALLBACKS[source] ?? source;
}

export function getAiRoleLabel(role: keyof typeof AI_ROLE_LABELS, t?: AiSettingsTranslator): string {
  return translateWithFallback(t, AI_ROLE_LABEL_KEYS[role], AI_ROLE_LABELS[role]);
}

export function buildProfileOptionsWithTranslator(
  profiles: Record<string, AIProfileDefinition>,
  t?: AiSettingsTranslator,
): Array<{ value: string; label: string }> {
  return Object.entries(profiles)
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([name, profile]) => ({
      value: name,
      label: buildProfileOptionLabel(name, profile, t),
    }));
}

export function summarizeProfileWithTranslator(
  profileName: string,
  profile: AIProfileDefinition,
  t?: AiSettingsTranslator,
): string {
  if (profile.provider) {
    return translateWithFallback(
      t,
      "aiSettings.profile.summaryWithProvider",
      `${profileName} maps to ${profile.model} via ${profile.provider}`,
      { name: profileName, model: profile.model, provider: profile.provider },
    );
  }

  return translateWithFallback(
    t,
    "aiSettings.profile.summary",
    `${profileName} maps to ${profile.model}`,
    { name: profileName, model: profile.model },
  );
}

export function formatAiSourceLabelWithTranslator(
  source: EffectiveAgentAISettings["effective_source"],
  t?: AiSettingsTranslator,
): string {
  return translateWithFallback(t, AI_SOURCE_LABEL_KEYS[source], AI_SOURCE_LABEL_FALLBACKS[source]);
}

function buildProfileOptionLabel(
  name: string,
  profile: AIProfileDefinition,
  t?: AiSettingsTranslator,
): string {
  return translateWithFallback(
    t,
    "aiSettings.profile.optionLabel",
    `${name} - ${profile.model}`,
    { name, model: profile.model },
  );
}

function translateWithFallback(
  t: AiSettingsTranslator | undefined,
  key: DashboardTranslationKey,
  fallback: string,
  values?: DashboardTranslationValues,
): string {
  return t ? t(key, values) : interpolateFallback(fallback, values);
}

function interpolateFallback(template: string, values?: DashboardTranslationValues): string {
  if (!values) {
    return template;
  }

  return template.replace(/\{(\w+)\}/g, (match, name: string) => {
    const value = values[name];
    return value == null ? match : String(value);
  });
}
