import { NextRequest, NextResponse } from "next/server";

export function proxy(request: NextRequest) {
  const token = request.cookies.get("session_token");
  const { pathname } = request.nextUrl;
  const isLoginPage = pathname === "/login";
  const isActivationPage = pathname === "/activate";

  // Keep public onboarding pages reachable without a session cookie.
  if (!token && !isLoginPage && !isActivationPage) {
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
     * - api/ routes (handled by Next.js rewrites → backend)
     */
    "/((?!_next/static|_next/image|favicon.ico|sitemap\\.xml|robots\\.txt|api/|healthz).*)",
  ],
};
