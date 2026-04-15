import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { proxy } from "./proxy";

function buildRequest(pathname: string, sessionToken?: string) {
  const headers = new Headers();

  if (sessionToken) {
    headers.set("cookie", `session_token=${sessionToken}`);
  }

  return new NextRequest(`http://localhost:3000${pathname}`, { headers });
}

describe("proxy", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("rewrites API requests to the configured gateway origin", () => {
    vi.stubEnv("HIVE_GATEWAY_INTERNAL_URL", "http://hive-gateway.openhive.svc.cluster.local:8080");

    const response = proxy(buildRequest("/api/auth/me"));

    expect(response.status).toBe(200);
    expect(response.headers.get("x-middleware-rewrite")).toBe(
      "http://hive-gateway.openhive.svc.cluster.local:8080/api/auth/me",
    );
  });

  it("rewrites /healthz to the gateway health endpoint", () => {
    const response = proxy(buildRequest("/healthz?full=1"));

    expect(response.status).toBe(200);
    expect(response.headers.get("x-middleware-rewrite")).toBe(
      "http://127.0.0.1:8080/healthz?full=1",
    );
  });

  it("allows unauthenticated users to visit /login", () => {
    const response = proxy(buildRequest("/login"));

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
  });

  it("allows unauthenticated users to visit /activate", () => {
    const response = proxy(buildRequest("/activate?token=abc"));

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
  });

  it("allows unauthenticated probes to visit /dashboard-healthz", () => {
    const response = proxy(buildRequest("/dashboard-healthz"));

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
  });

  it("redirects unauthenticated users away from protected routes", () => {
    const response = proxy(buildRequest("/projects"));

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe(
      "http://localhost:3000/login",
    );
  });

  it("redirects authenticated users away from /login", () => {
    const response = proxy(buildRequest("/login", "test-token"));

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe(
      "http://localhost:3000/projects",
    );
  });
});
