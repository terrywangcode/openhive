"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { ApiError, platformApi, projectsApi, templatesApi } from "@/lib/api";
import { ProjectCard } from "@/components/project-card";
import { useE2eMocks } from "@/lib/e2e-mocks";
import type { PlatformHealth } from "@/types/api";

const E2E_PLATFORM_HEALTH: PlatformHealth = {
  status: "ok",
  db: "healthy",
  agents: { active: 2 },
};

export default function ProjectsPage() {
  const [showModal, setShowModal] = useState(false);
  const e2eMocks = useE2eMocks();

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: () => projectsApi.list(),
    enabled: !e2eMocks,
    refetchInterval: 30_000,
  });

  const healthQuery = useQuery({
    queryKey: ["platform-health"],
    queryFn: () => platformApi.health(),
    enabled: !e2eMocks,
    refetchInterval: 60_000,  // refresh every 60 s
  });

  const projects = e2eMocks ? e2eMocks.mockProjects : (projectsQuery.data ?? []);
  const isPending = e2eMocks ? false : projectsQuery.isPending;
  const error = e2eMocks ? null : projectsQuery.error;
  const health = e2eMocks ? E2E_PLATFORM_HEALTH : healthQuery.data;

  if (isPending) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-gray-500">Loading projects…</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-red-600">Failed to load projects. Please try again.</div>
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      {health && <PlatformStatusWidget health={health} />}

      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Projects</h1>
        <div className="flex items-center gap-4">
          <span className="text-sm text-gray-500">
            {projects.length} project{projects.length !== 1 ? "s" : ""}
          </span>
          <button
            onClick={() => setShowModal(true)}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-md transition-colors"
          >
            + New Project
          </button>
        </div>
      </div>

      {projects.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm sm:p-10">
          <div className="mx-auto max-w-3xl text-center">
            <div className="mb-4 text-4xl">🐝</div>
            <h2 className="text-2xl font-semibold text-gray-900">Create your first project</h2>
            <p className="mx-auto mt-3 max-w-2xl text-sm leading-6 text-gray-600">
              Your dashboard account is ready. Most teams start here: create a project,
              open Local Chat, and run one Keeper plus Scout loop without any external IM credentials.
            </p>
          </div>

          <div className="mt-8 grid gap-4 md:grid-cols-3">
            <OnboardingStep
              step="1"
              title="Name the project"
              description="Create the workspace that Keeper, Scouts, runs, and audit history will belong to."
            />
            <OnboardingStep
              step="2"
              title="Open Local Chat"
              description="Send the first Keeper message in the dashboard and create a zero-dependency Scout room."
            />
            <OnboardingStep
              step="3"
              title="Add Feishu later"
              description="Feishu remains optional until you want real external messaging beyond Local Chat."
            />
          </div>

          <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
            <button
              onClick={() => setShowModal(true)}
              className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700"
            >
              + New Project
            </button>
            <p className="text-center text-xs text-gray-500">
              You will land on the new project&apos;s setup page right after creation.
            </p>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {projects.map((project) => (
            <ProjectCard key={project.project_id} project={project} />
          ))}
        </div>
      )}

      {showModal && <NewProjectModal onClose={() => setShowModal(false)} />}
    </div>
  );
}

function OnboardingStep({
  step,
  title,
  description,
}: {
  step: string;
  title: string;
  description: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50 p-5 text-left">
      <div className="flex items-center gap-3">
        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-900 text-sm font-semibold text-white">
          {step}
        </div>
        <h3 className="text-sm font-semibold text-gray-900">{title}</h3>
      </div>
      <p className="mt-3 text-sm leading-6 text-gray-600">{description}</p>
    </div>
  );
}

function PlatformStatusWidget({ health }: { health: PlatformHealth }) {
  const isOk = health.status === "ok";
  const dbOk = health.db === "healthy";

  return (
    <div
      className={`mb-6 px-4 py-3 rounded-lg border flex items-center gap-6 text-sm ${
        isOk
          ? "bg-green-50 border-green-200 text-green-800"
          : "bg-amber-50 border-amber-200 text-amber-800"
      }`}
    >
      <span className="font-semibold">Platform Status</span>
      <span
        className={`flex items-center gap-1 ${isOk ? "text-green-700" : "text-amber-700"}`}
      >
        <span
          className={`inline-block w-2 h-2 rounded-full ${isOk ? "bg-green-500" : "bg-amber-500"}`}
        />
        {isOk ? "Healthy" : "Degraded"}
      </span>
      <span className="text-gray-500">
        DB: <span className={dbOk ? "text-green-700" : "text-red-600"}>{health.db}</span>
      </span>
      <span className="text-gray-500">
        Active agents:{" "}
        <span className="font-medium text-gray-800">{health.agents.active}</span>
      </span>
    </div>
  );
}

// ============================================================================
// New Project Modal
// ============================================================================

function NewProjectModal({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [projectName, setProjectName] = useState("");
  const [keywordsRaw, setKeywordsRaw] = useState("");
  const [templateName, setTemplateName] = useState<string | null>(null);
  const [formError, setFormError] = useState("");

  const { data: templates = [] } = useQuery({
    queryKey: ["templates"],
    queryFn: () => templatesApi.list(),
  });

  const create = useMutation({
    mutationFn: () =>
      projectsApi.create({
        project_name: projectName.trim(),
        keywords: keywordsRaw
          .split(",")
          .map((k) => k.trim())
          .filter(Boolean),
        template_name: templateName,
      }),
    onSuccess: (project) => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      onClose();
      router.push(`/projects/${project.project_id}?setup=created`);
    },
    onError: (err) => {
      setFormError(
        err instanceof ApiError ? err.message : "Failed to create project. Please try again."
      );
    },
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!projectName.trim()) return;
    setFormError("");
    create.mutate();
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 px-4">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-md p-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">New Project</h2>

        {formError && (
          <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
            {formError}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="project-template" className="block text-sm font-medium text-gray-700 mb-1">
              Template
            </label>
            <select
              id="project-template"
              value={templateName ?? ""}
              onChange={(e) => setTemplateName(e.target.value || null)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent bg-white"
            >
              <option value="">Custom — start from scratch</option>
              {templates.map((t) => (
                <option key={t.key} value={t.key}>
                  {t.name}{t.description ? ` — ${t.description}` : ""}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="project-name" className="block text-sm font-medium text-gray-700 mb-1">
              Project Name <span className="text-red-500">*</span>
            </label>
            <input
              id="project-name"
              type="text"
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              placeholder="e.g. Xiaomi Auto Sentiment Monitor"
              required
              autoFocus
              className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
            />
          </div>
          <div>
            <label htmlFor="project-keywords" className="block text-sm font-medium text-gray-700 mb-1">
              Keywords
              <span className="ml-1 text-xs text-gray-400">(comma-separated, optional)</span>
            </label>
            <input
              id="project-keywords"
              type="text"
              value={keywordsRaw}
              onChange={(e) => setKeywordsRaw(e.target.value)}
              placeholder="e.g. brake failure, quality issue, recall"
              className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
            />
          </div>

          <div className="flex justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              disabled={create.isPending}
              className="px-4 py-2 text-sm text-gray-600 hover:text-gray-900 border border-gray-300 rounded-md hover:bg-gray-50 transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={create.isPending || !projectName.trim()}
              className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white text-sm font-medium rounded-md transition-colors"
            >
              {create.isPending ? "Creating…" : "Create Project"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
