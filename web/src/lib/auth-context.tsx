"use client";

import {
  createContext,
  useCallback,
  useContext,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import type { CurrentUser } from "@/types/api";
import { ApiError, authApi } from "@/lib/api";

interface AuthContextValue {
  user: CurrentUser | null;
  isLoading: boolean;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const router = useRouter();

  const { data: user, isLoading } = useQuery({
    queryKey: ["auth", "me"],
    queryFn: authApi.me,
    retry: (failureCount, error) => {
      // Don't retry on 401 — user is simply not logged in
      if (error instanceof ApiError && error.status === 401) return false;
      return failureCount < 1;
    },
    staleTime: 5 * 60_000, // 5 minutes
  });

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // Logout may redirect (302), which fetch treats as an error
      // when the response is not JSON. That's fine.
    }
    queryClient.removeQueries({ queryKey: ["auth", "me"] });
    router.push("/login");
  }, [queryClient, router]);

  return (
    <AuthContext.Provider
      value={{ user: user ?? null, isLoading, logout }}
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
