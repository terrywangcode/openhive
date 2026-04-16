"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { AuthProvider } from "@/lib/auth-context";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { ResolvedDashboardLanguage } from "@/lib/dashboard-language";

export function Providers({
  children,
  initialResolvedLanguage,
}: {
  children: React.ReactNode;
  initialResolvedLanguage: ResolvedDashboardLanguage;
}) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000, // 30 seconds
            retry: 1,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      <DashboardLanguageProvider initialResolvedLanguage={initialResolvedLanguage}>
        <AuthProvider>{children}</AuthProvider>
      </DashboardLanguageProvider>
    </QueryClientProvider>
  );
}
