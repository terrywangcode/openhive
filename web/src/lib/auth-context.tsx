"use client";

import {
  createContext,
  useEffect,
  useRef,
  useCallback,
  useContext,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import type { CurrentUser } from "@/types/api";
import { ApiError, authApi } from "@/lib/api";
import { setE2eAuthenticated, useE2eMocks } from "@/lib/e2e-mocks";
import { isPublicDashboardPath } from "@/lib/public-dashboard-routes";

interface AuthContextValue {
  user: CurrentUser | null;
  isLoading: boolean;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const e2eMocks = useE2eMocks();
  const handledInvalidSessionPath = useRef<string | null>(null);

  const { data: user, error, isLoading } = useQuery({
    queryKey: ["auth", "me"],
    queryFn: authApi.me,
    enabled: !e2eMocks,
    retry: (failureCount, error) => {
      // Don't retry on 401 — user is simply not logged in
      if (error instanceof ApiError && error.status === 401) return false;
      return failureCount < 1;
    },
    staleTime: 5 * 60_000, // 5 minutes
  });

  const isPublicPath = isPublicDashboardPath(pathname ?? "/");
  const isUnauthorized = error instanceof ApiError && error.status === 401;

  useEffect(() => {
    if (e2eMocks || !isUnauthorized || isPublicPath) {
      handledInvalidSessionPath.current = null;
      return;
    }

    const currentPath = pathname ?? "/";
    if (handledInvalidSessionPath.current === currentPath) {
      return;
    }
    handledInvalidSessionPath.current = currentPath;

    let isActive = true;
    const clearInvalidSession = async () => {
      try {
        await authApi.logout();
      } catch {
        // Best effort only: even if logout fails, still move the user away from the protected shell.
      }
      if (!isActive) {
        return;
      }
      queryClient.removeQueries({ queryKey: ["auth", "me"] });
      router.replace("/login");
    };

    void clearInvalidSession();

    return () => {
      isActive = false;
    };
  }, [e2eMocks, isPublicPath, isUnauthorized, pathname, queryClient, router]);

  const logout = useCallback(async () => {
    if (e2eMocks) {
      setE2eAuthenticated(false);
      queryClient.removeQueries({ queryKey: ["auth", "me"] });
      router.push("/login");
      return;
    }
    try {
      await authApi.logout();
    } catch {
      // Logout may redirect (302), which fetch treats as an error
      // when the response is not JSON. That's fine.
    }
    queryClient.removeQueries({ queryKey: ["auth", "me"] });
    router.push("/login");
  }, [e2eMocks, queryClient, router]);

  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : (user ?? null);
  const effectiveLoading = e2eMocks ? false : isLoading;

  return (
    <AuthContext.Provider
      value={{ user: effectiveUser, isLoading: effectiveLoading, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (ctx === null) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
