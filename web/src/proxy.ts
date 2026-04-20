import { NextRequest, NextResponse } from "next/server";

import { getGatewayInternalOrigin, shouldProxyToGateway } from "@/lib/gateway-proxy";
import { isPublicDashboardPath } from "@/lib/public-dashboard-routes";

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  if (shouldProxyToGateway(pathname)) {
    const targetUrl = new URL(`${pathname}${search}`, `${getGatewayInternalOrigin()}/`);
    return NextResponse.rewrite(targetUrl);
  }

  const token = request.cookies.get("session_token");
  const isLoginPage = pathname === "/login";

  // Keep public onboarding pages and local dashboard health probes reachable without a session cookie.
  if (!token && !isPublicDashboardPath(pathname)) {
    return NextResponse.redirect(new URL("/login", request.url));
  }

  if (token && isLoginPage) {
    return NextResponse.redirect(new URL("/projects", request.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    /*
     * Match all request paths except:
     * - _next/static (static files)
     * - _next/image (image optimisation)
     * - favicon.ico, sitemap.xml, robots.txt
     */
    "/((?!_next/static|_next/image|favicon.ico|sitemap\\.xml|robots\\.txt).*)",
  ],
};
