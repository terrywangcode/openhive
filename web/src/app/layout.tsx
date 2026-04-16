import type { Metadata } from "next";
import { AppShell } from "@/components/ui/app-shell";
import { getServerResolvedDashboardLanguage } from "@/lib/dashboard-language-server";
import { Providers } from "@/lib/providers";
import "./globals.css";

const DASHBOARD_METADATA = {
  en: {
    title: "OpenHive Dashboard",
    description: "Agent operations dashboard for the OpenHive platform preview",
  },
  "zh-CN": {
    title: "OpenHive 控制台",
    description: "用于 OpenHive 平台预览环境的 Agent 运营控制台",
  },
} as const;

export async function generateMetadata(): Promise<Metadata> {
  const resolvedLanguage = await getServerResolvedDashboardLanguage();
  return DASHBOARD_METADATA[resolvedLanguage.effective];
}

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const resolvedLanguage = await getServerResolvedDashboardLanguage();

  return (
    <html lang={resolvedLanguage.effective} className="h-full antialiased" suppressHydrationWarning>
      <body className="min-h-full bg-background text-foreground">
        <Providers initialResolvedLanguage={resolvedLanguage}>
          <AppShell>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}
