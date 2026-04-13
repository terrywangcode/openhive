import { afterEach, describe, expect, it, vi } from "vitest";

import { channelsApi, scoutsApi } from "@/lib/api";

describe("typed DELETE facade calls", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("handles 204 delete responses for channels", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(null, {
        status: 204,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(channelsApi.delete("proj-001", "chan-123")).resolves.toBeUndefined();
    expect(fetchMock).toHaveBeenCalledWith("/api/projects/proj-001/channels/chan-123", {
      method: "DELETE",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
    });
  });

  it("encodes scout identifiers in typed delete paths", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(null, {
        status: 204,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(scoutsApi.delete("proj-001", "oc_group/1")).resolves.toBeUndefined();
    expect(fetchMock).toHaveBeenCalledWith("/api/projects/proj-001/scouts/oc_group%2F1", {
      method: "DELETE",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
    });
  });
});
