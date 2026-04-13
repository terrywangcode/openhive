import { describe, expect, it, vi } from "vitest";

import { createApiClient } from "@/lib/api-client";

describe("createApiClient", () => {
  it("serializes path and query parameters for GET requests", async () => {
    const requester = vi.fn().mockResolvedValue({ message: "ok" });
    const client = createApiClient(requester);

    await client.GET("/api/auth/activate/status", {
      params: { query: { token: "hello world" } },
    });

    expect(requester).toHaveBeenCalledWith("/api/auth/activate/status?token=hello+world", {
      method: "GET",
      body: undefined,
    });
  });

  it("fills path params and JSON-encodes request bodies", async () => {
    const requester = vi.fn().mockResolvedValue({ message: "ok" });
    const client = createApiClient(requester);

    await client.POST("/api/admin/users/{username}/reset-password", {
      params: { path: { username: "alice@example.com" } },
      body: { new_password: "new-password-123" },
    });

    expect(requester).toHaveBeenCalledWith("/api/admin/users/alice%40example.com/reset-password", {
      method: "POST",
      body: JSON.stringify({ new_password: "new-password-123" }),
    });
  });
});
