import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import { Providers } from "@/lib/providers";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "OpenHive Dashboard",
  description: "Multi-agent platform monitoring dashboard",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-gray-50">
        <Providers>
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
                      className="text-sm font-medium text-gray-500 hover:text-gray-900 inline-flex items-center border-b-2 border-transparent hover:border-gray-300 h-16"
                    >
                      Projects
                    </Link>
                    <Link
                      href="/audit"
                      className="text-sm font-medium text-gray-500 hover:text-gray-900 inline-flex items-center border-b-2 border-transparent hover:border-gray-300 h-16"
                    >
                      Audit Log
                    </Link>
                    <Link
                      href="/admin"
                      className="text-sm font-medium text-gray-500 hover:text-gray-900 inline-flex items-center border-b-2 border-transparent hover:border-gray-300 h-16"
                    >
                      Admin
                    </Link>
                  </div>
                </div>
              </div>
            </div>
          </nav>
          <main className="flex-1">{children}</main>
        </Providers>
      </body>
    </html>
  );
}
