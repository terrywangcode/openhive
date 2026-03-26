import { NextRequest, NextResponse } from "next/server";

export function middleware(request: NextRequest) {
  const token = request.cookies.get("session_token");
  const { pathname } = request.nextUrl;
  const isLoginPage = pathname === "/login";

  // Unauthenticated user trying to access a protected page → redirect to login
  if (!token && !isLoginPage) {
    return NextResponse.redirect(new URL("/login", request.url));
  }

  // Authenticated user visiting login page → redirect to dashboard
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
