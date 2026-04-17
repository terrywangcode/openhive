import { describe, expect, it } from "vitest";

import {
  buildOverrideOptions,
  buildOverrideOptionsWithTranslator,
  buildProfileOptions,
  buildProfileOptionsWithTranslator,
  formatAiSourceLabel,
  formatAiSourceLabelWithTranslator,
  summarizeProfile,
  summarizeProfileWithTranslator,
} from "@/lib/ai-settings";

const profiles = {
  premium: {
    model: "claude-sonnet-4-6",
    provider: "anthropic",
    max_tokens: 8192,
    temperature: 0.2,
  },
  balanced: {
    model: "qwen3-max",
    provider: "qwen",
    max_tokens: 4096,
    temperature: 0.3,
  },
};

describe("ai-settings helpers", () => {
  it("builds stable profile options sorted by name", () => {
    expect(buildProfileOptions(profiles)).toEqual([
      { value: "balanced", label: "balanced - qwen3-max" },
      { value: "premium", label: "premium - claude-sonnet-4-6" },
    ]);
  });

  it("prepends an inherit option for override selects", () => {
    expect(buildOverrideOptions(profiles)[0]).toEqual({ value: "", label: "Inherit" });
  });

  it("formats readable source labels and profile summaries", () => {
    expect(formatAiSourceLabel("group_scout_override")).toBe("Group Scout override");
    expect(summarizeProfile("premium", profiles.premium)).toContain("claude-sonnet-4-6");
  });

  it("supports centralized translator-driven labels for additional locales", () => {
    const t = (key: string, values?: Record<string, string | number>) => {
      const templates: Record<string, string> = {
        "aiSettings.profile.optionLabel": "{name}｜{model}",
        "aiSettings.profile.summaryWithProvider": "{name} => {model} via {provider}",
        "aiSettings.source.groupScoutOverride": "群组 Scout 覆盖",
      };
      const template = templates[key] ?? key;
      return template.replace(/\{(\w+)\}/g, (_, name: string) => String(values?.[name] ?? ""));
    };

    expect(buildProfileOptionsWithTranslator(profiles, t)[0]).toEqual({
      value: "balanced",
      label: "balanced｜qwen3-max",
    });
    expect(buildOverrideOptionsWithTranslator(profiles, "继承平台默认值", t)[0]).toEqual({
      value: "",
      label: "继承平台默认值",
    });
    expect(summarizeProfileWithTranslator("premium", profiles.premium, t)).toBe(
      "premium => claude-sonnet-4-6 via anthropic",
    );
    expect(formatAiSourceLabelWithTranslator("group_scout_override", t)).toBe("群组 Scout 覆盖");
  });
});
