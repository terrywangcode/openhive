import { describe, expect, it } from "vitest";
import { hasActiveExtensionFilters } from "./state";

describe("hasActiveExtensionFilters", () => {
  it("returns false when every extension filter is pristine", () => {
    expect(hasActiveExtensionFilters({
      typeFilter: "",
      sourceFilter: "",
      trustFilter: "",
      searchQuery: "",
    })).toBe(false);
  });

  it("returns true when any structured filter is selected", () => {
    expect(hasActiveExtensionFilters({
      typeFilter: "bundle",
      sourceFilter: "",
      trustFilter: "",
      searchQuery: "",
    })).toBe(true);
  });

  it("ignores whitespace-only search input and treats real queries as active", () => {
    expect(hasActiveExtensionFilters({
      typeFilter: "",
      sourceFilter: "",
      trustFilter: "",
      searchQuery: "   ",
    })).toBe(false);

    expect(hasActiveExtensionFilters({
      typeFilter: "",
      sourceFilter: "",
      trustFilter: "",
      searchQuery: "analytics",
    })).toBe(true);
  });
});
