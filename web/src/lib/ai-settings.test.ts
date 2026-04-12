import { describe, expect, it } from "vitest";

import {
  buildOverrideOptions,
  buildProfileOptions,
  formatAiSourceLabel,
  summarizeProfile,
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
});
