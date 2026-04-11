"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth-context";

export function Navbar() {
  const { user, isLoading, logout } = useAuth();
  const pathname = usePathname();

  if (pathname === "/login") return null;

  const navLinkClass = (href: string) => {
    const isActive = pathname === href || pathname.startsWith(`${href}/`);
    return `inline-flex h-16 items-center border-b-2 text-sm font-medium transition-colors ${
      isActive
        ? "border-slate-900 text-slate-900"
        : "border-transparent text-gray-500 hover:border-gray-300 hover:text-gray-900"
    }`;
  };

  return (
    <nav className="bg-white border-b border-gray-200 shrink-0">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex justify-between h-16">
          <div className="flex items-center gap-8">
            <Link
              href="/projects"
              className="text-xl font-bold text-gray-900 hover:text-gray-700"
            >
              OpenHive
            </Link>
            <div className="hidden sm:flex sm:gap-6">
              <Link
                href="/projects"
                className={navLinkClass("/projects")}
              >
                Projects
              </Link>
              <Link
                href="/extensions"
                className={navLinkClass("/extensions")}
              >
                Extensions
              </Link>
              <Link
                href="/audit"
                className={navLinkClass("/audit")}
              >
                Audit Log
              </Link>
              <Link
                href="/usage"
                className={navLinkClass("/usage")}
              >
                Usage
              </Link>
              {user?.role === "admin" && (
                <Link
                  href="/admin"
                  className={navLinkClass("/admin")}
                >
                  Admin
                </Link>
              )}
            </div>
          </div>

          <div className="flex items-center gap-4">
            {isLoading ? (
              <div className="h-4 w-24 bg-gray-200 rounded animate-pulse" />
            ) : user ? (
              <>
                <Link
                  href="/settings"
                  className="text-sm text-gray-600 hover:text-gray-900"
                >
                  {user.username}
                  {user.role === "admin" && (
                    <span className="ml-1.5 text-xs bg-blue-100 text-blue-700 px-1.5 py-0.5 rounded">
                      admin
                    </span>
                  )}
                </Link>
                <button
                  onClick={logout}
                  className="text-sm text-gray-500 hover:text-gray-900"
                >
                  Logout
                </button>
              </>
            ) : null}
          </div>
        </div>
      </div>
    </nav>
  );
}
