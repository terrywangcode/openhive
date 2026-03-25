"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ApiError, projectsApi } from "@/lib/api";

export default function ProjectSettingsPage() {
  const params = useParams();
  const projectId = params.id as string;

  const { data: channel, isPending } = useQuery({
    queryKey: ["project-channel", projectId],
    queryFn: () => projectsApi.getChannel(projectId),
  });

  if (isPending) {
    return (
      <div className="max-w-2xl mx-auto px-4 sm:px-6 py-8">
        <div className="text-gray-500 text-sm">Loading…</div>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      {/* Breadcrumb */}
      <div>
        <Link href={`/projects/${projectId}`} className="text-sm text-gray-500 hover:text-gray-700">
          ← Back to Project
        </Link>
        <h1 className="text-2xl font-bold text-gray-900 mt-2">Project Settings</h1>
      </div>

      <FeishuChannelSection
        projectId={projectId}
        currentAppId={channel?.app_id ?? null}
        configured={channel?.configured ?? false}
      />
    </div>
  );
}

// ============================================================================
// Feishu Channel Section
// ============================================================================

function FeishuChannelSection({
  projectId,
  currentAppId,
  configured,
}: {
  projectId: string;
  currentAppId: string | null;
  configured: boolean;
}) {
  const queryClient = useQueryClient();
  const [appId, setAppId] = useState(currentAppId ?? "");
  const [appSecret, setAppSecret] = useState("");
  const [saveError, setSaveError] = useState("");
  const [testResult, setTestResult] = useState<{ valid: boolean; message: string } | null>(null);
  const [testing, setTesting] = useState(false);

  const save = useMutation({
    mutationFn: () =>
      projectsApi.updateChannel(projectId, {
        platform: "feishu",
        app_id: appId.trim(),
        app_secret: appSecret,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project-channel", projectId] });
      setAppSecret("");
      setSaveError("");
      setTestResult(null);
    },
    onError: (err) => {
      setSaveError(err instanceof ApiError ? err.message : "Failed to save. Please try again.");
    },
  });

  async function handleTest() {
    if (!appId.trim() || !appSecret) return;
    setTesting(true);
    setTestResult(null);
    try {
      const result = await projectsApi.testChannel(projectId, {
        app_id: appId.trim(),
        app_secret: appSecret,
      });
      setTestResult(result);
    } catch {
      setTestResult({ valid: false, message: "Test request failed. Please try again." });
    } finally {
      setTesting(false);
    }
  }

  const canSave = appId.trim().length > 0 && appSecret.length > 0;
  const canTest = canSave;

  return (
    <section className="bg-white border border-gray-200 rounded-lg p-6">
      <div className="flex items-center justify-between mb-1">
        <h2 className="text-base font-semibold text-gray-900">Feishu Channel</h2>
        <span
          className={`px-2 py-0.5 rounded-full text-xs font-medium ${
            configured
              ? "bg-green-100 text-green-700"
              : "bg-gray-100 text-gray-500"
          }`}
        >
          {configured ? "Configured" : "Not configured"}
        </span>
      </div>
      <p className="text-sm text-gray-500 mb-6">
        Connect this project to a Feishu App so the Keeper can receive messages
        from the PM via Feishu bot.
      </p>

      {saveError && (
        <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
          {saveError}
        </div>
      )}

      {testResult && (
        <div
          className={`mb-4 px-3 py-2 text-sm rounded border ${
            testResult.valid
              ? "bg-green-50 text-green-700 border-green-200"
              : "bg-red-50 text-red-700 border-red-200"
          }`}
        >
          {testResult.valid ? "✓ " : "✗ "}
          {testResult.message}
        </div>
      )}

      <div className="space-y-4">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            App ID
          </label>
          <input
            type="text"
            value={appId}
            onChange={(e) => setAppId(e.target.value)}
            placeholder="cli_xxxxxxxxxxxxxxxx"
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            App Secret
            {configured && (
              <span className="ml-2 text-xs text-gray-400 font-normal">
                (leave blank to keep existing)
              </span>
            )}
          </label>
          <input
            type="password"
            value={appSecret}
            onChange={(e) => setAppSecret(e.target.value)}
            placeholder={configured ? "••••••••••••••••" : "Enter App Secret"}
            autoComplete="off"
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          />
        </div>

        <div className="flex gap-3 pt-1">
          <button
            type="button"
            onClick={handleTest}
            disabled={!canTest || testing}
            className="px-4 py-2 border border-gray-300 text-sm text-gray-700 rounded-md hover:bg-gray-50 disabled:opacity-50 transition-colors"
          >
            {testing ? "Testing…" : "Test Connection"}
          </button>
          <button
            type="button"
            onClick={() => save.mutate()}
            disabled={!canSave || save.isPending}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white text-sm font-medium rounded-md transition-colors"
          >
            {save.isPending ? "Saving…" : "Save"}
          </button>
        </div>
      </div>

      <div className="mt-6 pt-4 border-t border-gray-100 text-xs text-gray-400 space-y-1">
        <p>· The App Secret is encrypted before storage and never exposed via the API.</p>
        <p>· Find your App ID and App Secret in the <strong>Feishu Open Platform</strong> → App credentials.</p>
      </div>
    </section>
  );
}
