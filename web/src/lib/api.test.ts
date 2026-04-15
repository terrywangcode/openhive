import { afterEach, describe, expect, it, vi } from "vitest";

import { adminApi, channelsApi, scoutsApi } from "@/lib/api";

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

  it("posts write-only provider secret updates through the admin API facade", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          provider_id: "qwen",
          adapter_type: "openai_compatible",
          display_name: "Qwen",
          secret_binding_mode: "gateway_managed",
          secret_binding_status: "configured",
          models: [],
        }),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json",
          },
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await adminApi.setAiProviderSecret("qwen", { secret: "new-secret-value" });
    expect(fetchMock).toHaveBeenCalledWith("/api/admin/ai/providers/qwen/secret", {
      method: "PUT",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ secret: "new-secret-value" }),
    });
  });

  it("deletes stored provider secrets through the admin API facade", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          provider_id: "qwen",
          adapter_type: "openai_compatible",
          display_name: "Qwen",
          secret_binding_mode: "env",
          secret_binding_status: "bound",
          models: [],
        }),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json",
          },
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await adminApi.clearAiProviderSecret("qwen");
    expect(fetchMock).toHaveBeenCalledWith("/api/admin/ai/providers/qwen/secret", {
      method: "DELETE",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
    });
  });
});
