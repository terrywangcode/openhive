import { describe, expect, it } from "vitest";
import { hasRunFilters, hasSessionFilters } from "./project-console-toolbar-state";

describe("hasSessionFilters", () => {
  it("returns false when the session toolbar is pristine", () => {
    expect(hasSessionFilters({ source: "", agentId: "" })).toBe(false);
  });

  it("returns true when either session filter is selected", () => {
    expect(hasSessionFilters({ source: "web_direct", agentId: "" })).toBe(true);
    expect(hasSessionFilters({ source: "", agentId: "keeper:proj-001" })).toBe(true);
  });
});

describe("hasRunFilters", () => {
  it("returns false when the run toolbar is pristine", () => {
    expect(hasRunFilters({ agentId: "", status: "" })).toBe(false);
  });

  it("returns true when either run filter is selected", () => {
    expect(hasRunFilters({ agentId: "keeper:proj-001", status: "" })).toBe(true);
    expect(hasRunFilters({ agentId: "", status: "running" })).toBe(true);
  });
});
