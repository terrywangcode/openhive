import { describe, expect, it } from "vitest";
import { hasActiveProjectFilters, resolveProjectStatusScope } from "./state";

describe("hasActiveProjectFilters", () => {
  it("returns false when search and filters are pristine", () => {
    expect(hasActiveProjectFilters({
      query: "",
      statusFilter: "active",
      keeperFilter: "all",
    })).toBe(false);
  });

  it("returns true for non-empty search queries after trimming", () => {
    expect(hasActiveProjectFilters({
      query: "  atlas  ",
      statusFilter: "active",
      keeperFilter: "all",
    })).toBe(true);
  });

  it("returns true when either structured filter changes", () => {
    expect(hasActiveProjectFilters({
      query: "",
      statusFilter: "all",
      keeperFilter: "all",
    })).toBe(true);

    expect(hasActiveProjectFilters({
      query: "",
      statusFilter: "active",
      keeperFilter: "active",
    })).toBe(true);
  });
});

describe("resolveProjectStatusScope", () => {
  it("keeps the active default narrow until the operator expands it", () => {
    expect(resolveProjectStatusScope("active")).toEqual(["active"]);
    expect(resolveProjectStatusScope("archived")).toEqual(["archived"]);
  });

  it("expands the all filter into the full lifecycle set", () => {
    expect(resolveProjectStatusScope("all")).toEqual(["active", "paused", "archived"]);
  });
});
