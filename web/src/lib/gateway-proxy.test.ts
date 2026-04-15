import { afterEach, describe, expect, it, vi } from "vitest";

import { getGatewayInternalOrigin, shouldProxyToGateway } from "@/lib/gateway-proxy";

describe("gateway proxy helpers", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("defaults to the local gateway origin", () => {
    expect(getGatewayInternalOrigin()).toBe("http://127.0.0.1:8080");
  });

  it("normalizes a configured in-cluster gateway origin", () => {
    vi.stubEnv("HIVE_GATEWAY_INTERNAL_URL", "http://hive-gateway.openhive.svc.cluster.local:8080/");

    expect(getGatewayInternalOrigin()).toBe("http://hive-gateway.openhive.svc.cluster.local:8080");
  });

  it("identifies the gateway-backed same-origin paths", () => {
    expect(shouldProxyToGateway("/api/auth/me")).toBe(true);
    expect(shouldProxyToGateway("/healthz")).toBe(true);
    expect(shouldProxyToGateway("/dashboard-healthz")).toBe(false);
    expect(shouldProxyToGateway("/projects")).toBe(false);
  });
});
