"use client";

import { useState } from "react";
import { ApiError, authApi } from "@/lib/api";
import { setE2eAuthenticated, useE2eMocks } from "@/lib/e2e-mocks";

export default function LoginClientPage({
  initialError = "",
  initialInfo = "",
}: {
  initialError?: string;
  initialInfo?: string;
}) {
  const e2eMocks = useE2eMocks();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(initialError);
  const [info] = useState(initialInfo);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      if (e2eMocks) {
        if (username === "admin" && password === "password") {
          setE2eAuthenticated(true);
          window.location.href = "/projects";
          return;
        }
        throw new ApiError(401, "Invalid username or password");
      }
      await authApi.login({ username, password });
      window.location.href = "/projects";
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setError("Invalid username or password");
      } else if (err instanceof ApiError && err.status === 403) {
        setError("Account activation required. Use the activation link sent after invite redemption.");
      } else {
        setError("Login failed. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 px-4">
      <div className="w-full max-w-sm">
        <form
          onSubmit={handleSubmit}
          className="bg-white rounded-lg shadow-sm border border-gray-200 p-8"
        >
          <h1 className="text-2xl font-bold text-gray-900 mb-2 text-center">
            OpenHive
          </h1>
          <p className="text-sm text-gray-500 mb-6 text-center">
            Multi-agent platform for business automation
          </p>

          {error && (
            <p className="text-sm text-red-600 mb-4 text-center">{error}</p>
          )}
          {info && !error && (
            <p className="text-sm text-emerald-700 mb-4 text-center">{info}</p>
          )}

          <div className="space-y-4">
            <div>
              <label
                htmlFor="username"
                className="block text-sm font-medium text-gray-700 mb-1"
              >
                Username
              </label>
              <input
                id="username"
                name="username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                autoComplete="username"
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              />
            </div>
            <div>
              <label
                htmlFor="password"
                className="block text-sm font-medium text-gray-700 mb-1"
              >
                Password
              </label>
              <input
                id="password"
                name="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full mt-6 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white font-medium py-2.5 px-4 rounded-md transition-colors"
          >
            {loading ? "Logging in..." : "Login"}
          </button>

          <p className="mt-4 text-center text-xs leading-5 text-gray-500">
            Redeemed an invite code in GatewayBot? Use the activation link from the bot first,
            then sign in here.
          </p>
        </form>
      </div>
    </div>
  );
}
