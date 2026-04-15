const DEFAULT_GATEWAY_INTERNAL_URL = "http://127.0.0.1:8080";

export function getGatewayInternalOrigin(): string {
  const configuredUrl = process.env.HIVE_GATEWAY_INTERNAL_URL ?? DEFAULT_GATEWAY_INTERNAL_URL;
  return configuredUrl.endsWith("/") ? configuredUrl.slice(0, -1) : configuredUrl;
}

export function shouldProxyToGateway(pathname: string): boolean {
  return pathname === "/api" || pathname.startsWith("/api/") || pathname === "/healthz";
}
