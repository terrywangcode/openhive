import { describe, expect, it } from "vitest";
import { hasActiveProjectFilters } from "./state";

describe("hasActiveProjectFilters", () => {
  it("returns false when search and filters are pristine", () => {
    expect(hasActiveProjectFilters({
      query: "",
      statusFilter: "all",
      keeperFilter: "all",
    })).toBe(false);
  });

  it("returns true for non-empty search queries after trimming", () => {
    expect(hasActiveProjectFilters({
      query: "  atlas  ",
      statusFilter: "all",
      keeperFilter: "all",
    })).toBe(true);
  });

  it("returns true when either structured filter changes", () => {
    expect(hasActiveProjectFilters({
      query: "",
      statusFilter: "active",
      keeperFilter: "all",
    })).toBe(true);

    expect(hasActiveProjectFilters({
      query: "",
      statusFilter: "all",
      keeperFilter: "active",
    })).toBe(true);
  });
});
