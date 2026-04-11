"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { ApiError, platformApi, projectsApi, templatesApi } from "@/lib/api";
import { ProjectCard } from "@/components/project-card";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { SelectField } from "@/components/ui/select-field";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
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
    refetchInterval: 60_000,
  });

  const projects = e2eMocks ? e2eMocks.mockProjects : (projectsQuery.data ?? []);
  const isPending = e2eMocks ? false : projectsQuery.isPending;
  const error = e2eMocks ? null : projectsQuery.error;
  const health = e2eMocks ? E2E_PLATFORM_HEALTH : healthQuery.data;

  if (isPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">Loading projects…</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">Failed to load projects. Please try again.</div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {health ? <PlatformStatusWidget health={health} /> : null}

      <PageHeader
        kicker="Workspace"
        title="Projects"
        subtitle="Create, inspect, and operate project workspaces from one shared console."
        actions={(
          <>
            <Chip tone="neutral">{projects.length} project{projects.length !== 1 ? "s" : ""}</Chip>
            <Button onClick={() => setShowModal(true)}>+ New Project</Button>
          </>
        )}
      />

      {projects.length === 0 ? (
        <Surface padding="spacious" className="text-center">
          <div className="mx-auto max-w-3xl">
            <div className="mb-4 text-4xl">🐝</div>
            <h2 className="text-2xl font-semibold text-[var(--text-primary)]">Create your first project</h2>
            <p className="mx-auto mt-3 max-w-2xl text-sm leading-6 text-[var(--text-secondary)]">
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
            <Button onClick={() => setShowModal(true)}>+ New Project</Button>
            <p className="text-center text-xs text-[var(--text-tertiary)]">
              You will land on the new project&apos;s setup page right after creation.
            </p>
          </div>
        </Surface>
      ) : (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
          {projects.map((project) => (
            <ProjectCard key={project.project_id} project={project} />
          ))}
        </div>
      )}

      <NewProjectModal open={showModal} onClose={() => setShowModal(false)} />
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
    <Surface tone="muted" padding="compact" className="text-left shadow-none">
      <div className="flex items-center gap-3">
        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--text-primary)] text-sm font-semibold text-white">
          {step}
        </div>
        <h3 className="text-sm font-semibold text-[var(--text-primary)]">{title}</h3>
      </div>
      <p className="mt-3 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
    </Surface>
  );
}

function PlatformStatusWidget({ health }: { health: PlatformHealth }) {
  const isOk = health.status === "ok";
  const dbOk = health.db === "healthy";

  return (
    <Surface tone="tint" padding="compact" className="flex flex-wrap items-center gap-4 sm:gap-6">
      <span className="text-sm font-semibold text-[var(--text-primary)]">Platform Status</span>
      <StatusBadge label={isOk ? "Healthy" : "Degraded"} tone={isOk ? "success" : "warning"} />
      <span className="text-sm text-[var(--text-secondary)]">
        DB: <span className={dbOk ? "text-emerald-700" : "text-rose-700"}>{health.db}</span>
      </span>
      <span className="text-sm text-[var(--text-secondary)]">
        Active agents: <span className="font-medium text-[var(--text-primary)]">{health.agents.active}</span>
      </span>
    </Surface>
  );
}

function NewProjectModal({ open, onClose }: { open: boolean; onClose: () => void }) {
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

  function resetAndClose() {
    setFormError("");
    setProjectName("");
    setKeywordsRaw("");
    setTemplateName(null);
    onClose();
  }

  const create = useMutation({
    mutationFn: () =>
      projectsApi.create({
        project_name: projectName.trim(),
        keywords: keywordsRaw
          .split(",")
          .map((keyword) => keyword.trim())
          .filter(Boolean),
        template_name: templateName,
      }),
    onSuccess: (project) => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      resetAndClose();
      router.push(`/projects/${project.project_id}?setup=created`);
    },
    onError: (err) => {
      setFormError(
        err instanceof ApiError ? err.message : "Failed to create project. Please try again.",
      );
    },
  });

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!projectName.trim()) {
      return;
    }
    setFormError("");
    create.mutate();
  }

  return (
    <Modal
      open={open}
      title="New Project"
      description="Create the workspace that Keeper, Scouts, runs, and audit history will belong to."
      onClose={resetAndClose}
      footer={(
        <>
          <Button variant="secondary" onClick={resetAndClose} disabled={create.isPending}>
            Cancel
          </Button>
          <Button type="submit" form="create-project-form" disabled={create.isPending || !projectName.trim()}>
            {create.isPending ? "Creating…" : "Create Project"}
          </Button>
        </>
      )}
    >
      {formError ? (
        <div className="mb-4 rounded-2xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
          {formError}
        </div>
      ) : null}

      <form id="create-project-form" onSubmit={handleSubmit} className="space-y-4">
        <SelectField
          id="project-template"
          label="Template"
          value={templateName ?? ""}
          onChange={(event) => setTemplateName(event.target.value || null)}
          options={[
            { value: "", label: "Custom — start from scratch" },
            ...templates.map((template) => ({
              value: template.key,
              label: `${template.name}${template.description ? ` — ${template.description}` : ""}`,
            })),
          ]}
        />

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">
            Project Name <span className="text-rose-500">*</span>
          </span>
          <input
            id="project-name"
            type="text"
            value={projectName}
            onChange={(event) => setProjectName(event.target.value)}
            placeholder="e.g. Xiaomi Auto Sentiment Monitor"
            required
            autoFocus
            className="w-full rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2.5 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] focus:border-[var(--border-strong)]"
          />
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">
            Keywords
            <span className="ml-1 text-xs text-[var(--text-tertiary)]">(comma-separated, optional)</span>
          </span>
          <input
            id="project-keywords"
            type="text"
            value={keywordsRaw}
            onChange={(event) => setKeywordsRaw(event.target.value)}
            placeholder="e.g. brake failure, quality issue, recall"
            className="w-full rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2.5 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] focus:border-[var(--border-strong)]"
          />
        </label>
      </form>
    </Modal>
  );
}
