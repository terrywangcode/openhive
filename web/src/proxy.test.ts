import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { proxy } from "./proxy";

function buildRequest(pathname: string, sessionToken?: string) {
  const headers = new Headers();

  if (sessionToken) {
    headers.set("cookie", `session_token=${sessionToken}`);
  }

  return new NextRequest(`http://localhost:3000${pathname}`, { headers });
}

describe("proxy", () => {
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
