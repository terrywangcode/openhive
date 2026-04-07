"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, authApi } from "@/lib/api";

type ActivationMode = "new_account" | "existing_account";
type ActivationState = "checking" | "pending_activation" | "already_activated" | "invalid_or_expired";

export default function ActivateClientPage({
  initialToken,
}: {
  initialToken: string;
}) {
  const router = useRouter();
  const [mode, setMode] = useState<ActivationMode>("new_account");
  const [token, setToken] = useState(initialToken);
  const [activationState, setActivationState] = useState<ActivationState>("checking");
  const [statusMessage, setStatusMessage] = useState("");
  const [username, setUsername] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    void (async () => {
      if (!initialToken.trim()) {
        setActivationState("invalid_or_expired");
        setStatusMessage("Activation link is invalid or has expired.");
        return;
      }
      try {
        const result = await authApi.activationStatus(initialToken.trim());
        setActivationState(result.status);
        setStatusMessage(result.message);
      } catch {
        setActivationState("invalid_or_expired");
        setStatusMessage("Activation link is invalid or has expired.");
      }
    })();
  }, [initialToken]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    if (!token.trim()) {
      setError("Activation token is required.");
      return;
    }
    if (!username.trim()) {
      setError("Username is required.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }

    if (mode === "new_account" && password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      const result = mode === "new_account"
        ? await authApi.activate({
            token: token.trim(),
            username: username.trim(),
            password,
            name: name.trim() || undefined,
          })
        : await authApi.bindExistingAccount({
            token: token.trim(),
            username: username.trim(),
            password,
          });
      router.push(`/login?activated=1&username=${encodeURIComponent(result.username)}`);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 404 || err.status === 410) {
          setError("Activation link is invalid or has expired.");
        } else if (err.status === 401) {
          setError("Invalid username or password.");
        } else if (err.status === 409) {
          setError(err.message);
        } else {
          setError("Activation failed. Please try again.");
        }
      } else {
        setError("Activation failed. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  }

  if (activationState === "checking") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50 px-4">
        <div className="w-full max-w-md rounded-lg border border-gray-200 bg-white p-8 text-center shadow-sm">
          <h1 className="text-2xl font-bold text-gray-900">Checking activation link...</h1>
          <p className="mt-3 text-sm text-gray-500">Please wait while we verify your invite admission.</p>
        </div>
      </div>
    );
  }

  if (activationState === "already_activated") {
    return (
      <ActivationStateCard
        title="Activation already completed"
        description={statusMessage || "This activation link has already been used."}
        ctaLabel="Go to Login"
        onClick={() => router.push("/login")}
      />
    );
  }

  if (activationState === "invalid_or_expired") {
    return (
      <ActivationStateCard
        title="Activation link unavailable"
        description={statusMessage || "Activation link is invalid or has expired."}
        secondaryText="Please request a new invite or ask an admin to reissue your activation link."
        ctaLabel="Go to Login"
        onClick={() => router.push("/login")}
      />
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 px-4">
      <div className="w-full max-w-md">
        <form
          onSubmit={handleSubmit}
          className="bg-white rounded-lg shadow-sm border border-gray-200 p-8"
        >
          <h1 className="text-2xl font-bold text-gray-900 mb-2 text-center">
            Activate OpenHive Account
          </h1>
          <p className="text-sm text-gray-500 mb-6 text-center">
            Finish setting up your Dashboard account after invite-code admission.
          </p>

          <div className="mb-6 space-y-2 rounded-lg border border-gray-200 bg-gray-50 p-3">
            <label className="flex items-start gap-3 text-sm text-gray-700">
              <input
                type="radio"
                name="activation-mode"
                checked={mode === "new_account"}
                onChange={() => setMode("new_account")}
                className="mt-0.5"
              />
              <span>
                <span className="font-medium text-gray-900">I am new to OpenHive</span>
                <span className="block text-xs text-gray-500">
                  Create a new Dashboard account for this admission.
                </span>
              </span>
            </label>
            <label className="flex items-start gap-3 text-sm text-gray-700">
              <input
                type="radio"
                name="activation-mode"
                checked={mode === "existing_account"}
                onChange={() => setMode("existing_account")}
                className="mt-0.5"
              />
              <span>
                <span className="font-medium text-gray-900">I already have an OpenHive account</span>
                <span className="block text-xs text-gray-500">
                  Bind this admission to an existing Dashboard account instead of creating a duplicate.
                </span>
              </span>
            </label>
          </div>

          {error && (
            <p className="text-sm text-red-600 mb-4 text-center">{error}</p>
          )}

          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="token">
                Activation Token
              </label>
              <input
                id="token"
                type="text"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                required
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="username">
                {mode === "new_account" ? "Username" : "Existing Username"}
              </label>
              <input
                id="username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                minLength={3}
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              />
            </div>

            <div>
              {mode === "new_account" ? (
                <>
                  <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="name">
                    Display Name
                  </label>
                  <input
                    id="name"
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                  />
                </>
              ) : (
                <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                  Use the username and password of your existing Dashboard account. This admission
                  will be attached to that account instead of creating a new one.
                </p>
              )}
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="password">
                {mode === "new_account" ? "Password" : "Existing Password"}
              </label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="new-password"
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              />
            </div>

            {mode === "new_account" && (
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="confirm-password">
                  Confirm Password
                </label>
                <input
                  id="confirm-password"
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                  autoComplete="new-password"
                  className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
              </div>
            )}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full mt-6 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white font-medium py-2.5 px-4 rounded-md transition-colors"
          >
            {loading
              ? (mode === "new_account" ? "Activating..." : "Binding...")
              : (mode === "new_account" ? "Activate Account" : "Bind Existing Account")}
          </button>
        </form>
      </div>
    </div>
  );
}

function ActivationStateCard({
  title,
  description,
  secondaryText,
  ctaLabel,
  onClick,
}: {
  title: string;
  description: string;
  secondaryText?: string;
  ctaLabel: string;
  onClick: () => void;
}) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 px-4">
      <div className="w-full max-w-md rounded-lg border border-gray-200 bg-white p-8 text-center shadow-sm">
        <h1 className="text-2xl font-bold text-gray-900">{title}</h1>
        <p className="mt-3 text-sm text-gray-600">{description}</p>
        {secondaryText && <p className="mt-2 text-sm text-gray-500">{secondaryText}</p>}
        <button
          type="button"
          onClick={onClick}
          className="mt-6 w-full rounded-md bg-blue-600 px-4 py-2.5 font-medium text-white transition-colors hover:bg-blue-700"
        >
          {ctaLabel}
        </button>
      </div>
    </div>
  );
}
