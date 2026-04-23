"use client";

import type { CSSProperties } from "react";
import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { ApiError, platformApi, projectsApi, templatesApi } from "@/lib/api";
import { ProjectOperationsTable } from "@/components/project-operations-table";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { DashboardErrorBoundary } from "@/components/ui/error-boundary";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { PageLoader } from "@/components/ui/page-loader";
import { SearchField } from "@/components/ui/search-field";
import { SelectField } from "@/components/ui/select-field";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import { TablePagination } from "@/components/ui/table-pagination";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { useE2eMocks } from "@/lib/e2e-mocks";
import {
  getSampleProjectCreateDraft,
  isSampleProjectCreateSource,
  SAMPLE_PROJECT_ID,
  SAMPLE_CREATE_SAMPLE_PROJECT_PARAM,
  SAMPLE_CREATE_SOURCE_PARAM,
} from "@/lib/sample-workspace";
import type { SampleProjectCreateDraft } from "@/lib/sample-workspace-types";
import type { PlatformHealth, ProjectSummary, TemplateInfo } from "@/types/api";
import { hasActiveProjectFilters } from "./state";

const E2E_PLATFORM_HEALTH: PlatformHealth = {
  status: "ok",
  db: "healthy",
  agents: { active: 2 },
};

const PAGE_SIZE = 10;
const PROJECT_PAGE_ACTION_TEXT_CLASS = "text-[0.82rem] font-normal tracking-[-0.02em]";
const PROJECT_DEFAULT_BUTTON_TEXT_CLASS = "text-[0.84rem] font-normal tracking-[-0.02em]";
const PROJECT_GHOST_HOVER_CLASS = "hover:![transform:translateY(-1px)] hover:!border-[#d7dbd4] hover:!bg-[#f6f7f4]";
const PROJECT_PRIMARY_HOVER_CLASS = "hover:![transform:translateY(-1px)] hover:!border-[#1c211f] hover:!bg-[#1c211f]";
const PROJECT_COMPACT_BUTTON_STYLE: CSSProperties = {
  fontSize: "0.82rem",
  lineHeight: "1.2",
  letterSpacing: "-0.02em",
  fontWeight: 400,
  paddingInline: "10px",
};
const PROJECTS_SETUP_GUIDE_STORAGE_KEY = "openhive.projects.setupGuide.dismissedAt";

type ProjectStatusFilter = "all" | ProjectSummary["status"];
type KeeperFilter = "all" | "active" | "needs_setup";
type ProjectCreateSource = "manual" | "sample";

export default function ProjectsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const { language, t } = useDashboardLanguage();
  const e2eMocks = useE2eMocks();
  const [manualModalOpen, setManualModalOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<ProjectStatusFilter>("all");
  const [keeperFilter, setKeeperFilter] = useState<KeeperFilter>("all");
  const [page, setPage] = useState(1);
  const [projectName, setProjectName] = useState("");
  const [keywordsRaw, setKeywordsRaw] = useState("");
  const [templateName, setTemplateName] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [setupGuideReady, setSetupGuideReady] = useState(false);
  const [setupGuideExpanded, setSetupGuideExpanded] = useState(false);
  const [dismissedSetupGuideAt, setDismissedSetupGuideAt] = useState<string | null>(null);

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

  const templatesQuery = useQuery({
    queryKey: ["templates"],
    queryFn: () => templatesApi.list(),
  });

  const projects = useMemo(
    () => {
      const source = e2eMocks ? e2eMocks.mockProjects : (projectsQuery.data ?? []);
      return [...source].sort(
        (left, right) => new Date(right.created_at).getTime() - new Date(left.created_at).getTime(),
      );
    },
    [e2eMocks, projectsQuery.data],
  );
  const isPending = e2eMocks ? false : projectsQuery.isPending;
  const error = e2eMocks ? null : projectsQuery.error;
  const health = e2eMocks ? E2E_PLATFORM_HEALTH : healthQuery.data;
  const templates = useMemo(() => templatesQuery.data ?? [], [templatesQuery.data]);
  const sampleCreateDraft = useMemo<SampleProjectCreateDraft | null>(() => {
    if (!isSampleProjectCreateSource(
      searchParams.get(SAMPLE_CREATE_SOURCE_PARAM),
      searchParams.get(SAMPLE_CREATE_SAMPLE_PROJECT_PARAM),
    )) {
      return null;
    }

    return getSampleProjectCreateDraft(language);
  }, [language, searchParams]);
  const createSource: ProjectCreateSource = sampleCreateDraft ? "sample" : "manual";
  const showModal = manualModalOpen || sampleCreateDraft != null;
  const effectiveProjectName = sampleCreateDraft && projectName.length === 0
    ? sampleCreateDraft.projectName
    : projectName;
  const effectiveKeywordsRaw = sampleCreateDraft && keywordsRaw.length === 0
    ? sampleCreateDraft.keywords.join(", ")
    : keywordsRaw;
  const effectiveTemplateName = sampleCreateDraft && templateName == null
    ? sampleCreateDraft.template.key
    : templateName;

  const filteredProjects = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();

    return projects.filter((project) => {
      const matchesQuery = normalizedQuery.length === 0
        || project.project_name.toLowerCase().includes(normalizedQuery)
        || project.pm_user_id.toLowerCase().includes(normalizedQuery)
        || project.project_id.toLowerCase().includes(normalizedQuery);
      const matchesStatus = statusFilter === "all" || project.status === statusFilter;
      const matchesKeeper = keeperFilter === "all"
        || (keeperFilter === "active" && project.keeper_status === "active")
        || (keeperFilter === "needs_setup" && project.keeper_status !== "active");
      return matchesQuery && matchesStatus && matchesKeeper;
    });
  }, [projects, query, statusFilter, keeperFilter]);

  const pagedProjects = useMemo(() => {
    const start = (page - 1) * PAGE_SIZE;
    return filteredProjects.slice(start, start + PAGE_SIZE);
  }, [filteredProjects, page]);

  const activeAgentCount = projects.reduce((sum, project) => sum + countEstimatedActiveAgents(project), 0);
  const readyForPairingCount = projects.filter((project) => project.keeper_status === "active").length;
  const totalNegatives = projects.reduce((sum, project) => sum + (project.today_signal_count ?? 0), 0);
  const activeProjectCount = projects.filter((project) => project.status === "active").length;
  const attentionCount = projects.filter(
    (project) => (project.pending_signal_count ?? 0) > 0 || (project.today_signal_count ?? 0) > 0,
  ).length;
  const projectsNeedingSetupCount = projects.filter((project) => projectNeedsSetup(project)).length;
  const latestProjectCreatedAt = projects[0]?.created_at ?? null;
  const showPlatformStatusSummary = health != null;
  const availableTemplates = useMemo<TemplateInfo[]>(() => {
    if (!sampleCreateDraft) {
      return templates;
    }

    return templates.some((template) => template.key === sampleCreateDraft.template.key)
      ? templates
      : [sampleCreateDraft.template, ...templates];
  }, [sampleCreateDraft, templates]);

  const templateOptions = [
    { value: "", label: t("projects.templateCustom") },
    ...availableTemplates.map((template) => ({
      value: template.key,
      label: `${template.name}${template.description ? ` - ${template.description}` : ""}`,
    })),
  ];
  const hasActiveFilters = hasActiveProjectFilters({
    query,
    statusFilter,
    keeperFilter,
  });
  const showSetupGuide = setupGuideReady
    && shouldShowProjectsSetupGuide(projects, dismissedSetupGuideAt);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }

    setDismissedSetupGuideAt(readProjectsSetupGuideDismissedAt(window.localStorage));
    setSetupGuideReady(true);
  }, []);

  const resetCreationDraft = () => {
    setFormError("");
    setProjectName("");
    setKeywordsRaw("");
    setTemplateName(null);
  };

  const openManualProjectModal = () => {
    if (sampleCreateDraft) {
      void router.replace("/projects");
    }
    resetCreationDraft();
    setManualModalOpen(true);
  };

  const openSampleWorkspace = () => {
    void router.push(`/projects/${SAMPLE_PROJECT_ID}`);
  };

  const closeModal = () => {
    setManualModalOpen(false);
    if (sampleCreateDraft) {
      void router.replace("/projects");
    }
    resetCreationDraft();
  };

  const resetProjectFilters = () => {
    setQuery("");
    setStatusFilter("all");
    setKeeperFilter("all");
    setPage(1);
  };

  const dismissSetupGuide = () => {
    setSetupGuideExpanded(false);

    if (typeof window === "undefined" || latestProjectCreatedAt == null) {
      setDismissedSetupGuideAt(latestProjectCreatedAt);
      return;
    }

    writeProjectsSetupGuideDismissedAt(window.localStorage, latestProjectCreatedAt);
    setDismissedSetupGuideAt(latestProjectCreatedAt);
  };

  const createProject = useMutation({
    mutationFn: () =>
      projectsApi.create({
        project_name: effectiveProjectName.trim(),
        keywords: effectiveKeywordsRaw
          .split(",")
          .map((keyword) => keyword.trim())
          .filter(Boolean),
        template_name: effectiveTemplateName,
      }),
    onSuccess: (project) => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      setManualModalOpen(false);
      resetCreationDraft();
      router.push(`/projects/${project.project_id}?setup=created${createSource === "sample" ? "&source=sample" : ""}`);
    },
    onError: (err) => {
      setFormError(
        err instanceof ApiError ? err.message : t("projects.errors.createFailed"),
      );
    },
  });

  const handleCreateProject = (event?: React.FormEvent) => {
    event?.preventDefault();
    if (!effectiveProjectName.trim()) {
      setFormError(t("projects.errors.nameRequired"));
      return;
    }
    setFormError("");
    createProject.mutate();
  };

  if (isPending) {
    return (
      <PageLoader
        title={t("projects.loadingTitle")}
        description={t("projects.loadingDescription")}
      />
    );
  }

  if (error) {
    return (
      <EmptyState
        title={t("projects.loadErrorTitle")}
        description={t("projects.loadErrorDescription")}
        tone="danger"
        actions={(
          <Button variant="secondary" onClick={() => void projectsQuery.refetch()} disabled={projectsQuery.isFetching}>
            {projectsQuery.isFetching ? t("projects.retrying") : t("projects.retry")}
          </Button>
        )}
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        kicker={t("projects.kicker")}
        title={t("projects.title")}
        subtitle={t("projects.subtitle")}
        shellContextVisible
        actionsClassName="w-full justify-between sm:w-auto sm:justify-end"
        actions={(
          <>
            <Button
              size="sm"
              variant="secondary"
              className={`min-w-[6rem] flex-1 justify-center px-[10px] shadow-none sm:flex-none ${PROJECT_PAGE_ACTION_TEXT_CLASS} ${PROJECT_GHOST_HOVER_CLASS}`}
              style={PROJECT_COMPACT_BUTTON_STYLE}
              onClick={openSampleWorkspace}
            >
              {t("projects.templates")}
            </Button>
            <Button
              size="sm"
              className={`min-w-[6.8rem] flex-1 justify-center px-[10px] shadow-none sm:flex-none ${PROJECT_PAGE_ACTION_TEXT_CLASS} ${PROJECT_PRIMARY_HOVER_CLASS}`}
              style={PROJECT_COMPACT_BUTTON_STYLE}
              onClick={openManualProjectModal}
            >
              {t("projects.newProject")}
            </Button>
          </>
        )}
      />

      <DashboardErrorBoundary
        title={t("projects.surfaceUnavailableTitle")}
        description={t("projects.surfaceUnavailableDescription")}
      >
        {showPlatformStatusSummary ? (
          <ProjectsPlatformSummary
            health={health}
            projectCount={projects.length}
            activeProjectCount={activeProjectCount}
            activeAgentCount={activeAgentCount}
            attentionCount={attentionCount}
          />
        ) : null}

        {projects.length === 0 ? (
          <ProjectsFirstRunWelcome
            onOpenSample={openSampleWorkspace}
            onCreateProject={openManualProjectModal}
          />
        ) : (
          <section className="space-y-4">
            {showSetupGuide ? (
              <ProjectsSetupGuide
                projectsNeedingSetupCount={projectsNeedingSetupCount}
                isExpanded={setupGuideExpanded}
                onToggleExpanded={() => setSetupGuideExpanded((current) => !current)}
                onDismiss={dismissSetupGuide}
              />
            ) : null}

            <Surface padding="compact" className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                    {t("projects.sectionKicker")}
                  </p>
                  <h2 className="mt-1 text-[1.05rem] font-semibold tracking-[-0.03em] text-[var(--text-primary)]">
                    {t("projects.sectionTitle")}
                  </h2>
                  <p className="mt-1 max-w-2xl text-sm leading-6 text-[var(--text-secondary)]">
                    {t("projects.sectionDescription")}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex h-8 shrink-0 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-[11px] text-[0.84rem] font-medium leading-[1.2] text-[var(--text-primary)] shadow-[var(--dashboard-shadow-soft)]">
                    {formatProjectCountLabel(t, filteredProjects.length)}
                  </span>
                  <Button
                    size="sm"
                    className={`min-w-[6.9rem] px-[10px] ${PROJECT_PAGE_ACTION_TEXT_CLASS} ${PROJECT_PRIMARY_HOVER_CLASS}`}
                    style={PROJECT_COMPACT_BUTTON_STYLE}
                    onClick={openManualProjectModal}
                  >
                    {t("projects.newProject")}
                  </Button>
                </div>
              </div>

              <div className="grid gap-3 md:grid-cols-3">
                <ProjectsMiniKpi label={t("projects.readyForPairing")} value={String(readyForPairingCount)} />
                <ProjectsMiniKpi label={t("projects.activeAgents")} value={String(activeAgentCount)} />
                <ProjectsMiniKpi label={t("projects.negativeToday")} value={String(totalNegatives)} />
              </div>

              <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
                <div className="flex flex-1 flex-wrap gap-2">
                  <SearchField
                    label={t("projects.searchProjects")}
                    value={query}
                    onChange={(event) => {
                      setQuery(event.target.value);
                      setPage(1);
                    }}
                    placeholder={t("projects.searchPlaceholder")}
                    controlSize="sm"
                    hideLabel
                    containerClassName="min-w-[14rem] flex-1"
                  />
                  <SelectField
                    label={t("projects.filters.projectStatus")}
                    value={statusFilter}
                    onChange={(event) => {
                      setStatusFilter(event.target.value as ProjectStatusFilter);
                      setPage(1);
                    }}
                    options={[
                      { value: "all", label: t("projects.filterStatusAll") },
                      { value: "active", label: t("projects.filterStatusActive") },
                      { value: "paused", label: t("projects.filterStatusPaused") },
                      { value: "archived", label: t("projects.filterStatusArchived") },
                    ]}
                    controlSize="sm"
                    hideLabel
                    containerClassName="min-w-[11rem]"
                  >
                  </SelectField>
                  <SelectField
                    label={t("projects.filters.keeperStatus")}
                    value={keeperFilter}
                    onChange={(event) => {
                      setKeeperFilter(event.target.value as KeeperFilter);
                      setPage(1);
                    }}
                    options={[
                      { value: "all", label: t("projects.filterKeeperAll") },
                      { value: "active", label: t("projects.filterKeeperActive") },
                      { value: "needs_setup", label: t("projects.filterKeeperNeedsSetup") },
                    ]}
                    controlSize="sm"
                    hideLabel
                    containerClassName="min-w-[12rem]"
                  >
                  </SelectField>
                </div>
                <div className="flex flex-wrap items-center gap-2 xl:justify-end">
                  <p className="text-sm text-[var(--text-tertiary)]">{t("projects.sortedByRecentActivity")}</p>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={resetProjectFilters}
                    disabled={!hasActiveFilters}
                  >
                    {t("projects.resetFilters")}
                  </Button>
                </div>
              </div>

              {filteredProjects.length === 0 ? (
                <EmptyState
                  title={t("projects.noMatchingTitle")}
                  description={t("projects.noMatchingDescription")}
                  actions={(
                    <Button variant="secondary" onClick={resetProjectFilters}>
                      {t("projects.resetFilters")}
                    </Button>
                  )}
                />
              ) : (
                <>
                  <ProjectOperationsTable projects={pagedProjects} />
                  <TablePagination
                    page={page}
                    pageSize={PAGE_SIZE}
                    total={filteredProjects.length}
                    itemLabel={t("projects.paginationItemLabel")}
                    onPageChange={setPage}
                  />
                </>
              )}
            </Surface>
          </section>
        )}

      <NewProjectModal
        open={showModal}
        onClose={closeModal}
        templateOptions={templateOptions}
        templateName={effectiveTemplateName}
        setTemplateName={setTemplateName}
        projectName={effectiveProjectName}
        setProjectName={setProjectName}
        keywordsRaw={effectiveKeywordsRaw}
        setKeywordsRaw={setKeywordsRaw}
        createSource={createSource}
        formError={formError}
        isPending={createProject.isPending}
        onSubmit={handleCreateProject}
        sampleCreateDraft={sampleCreateDraft}
      />
      </DashboardErrorBoundary>
    </div>
  );
}

export function ProjectsPageLoader() {
  const { t } = useDashboardLanguage();

  return (
    <PageLoader
      title={t("projects.page.loadingTitle")}
      description={t("projects.page.loadingDescription")}
    />
  );
}

export function ProjectsFirstRunWelcome({
  onOpenSample,
  onCreateProject,
}: {
  onOpenSample: () => void;
  onCreateProject: () => void;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div className="space-y-6">
      <Surface tone="tint" padding="compact" className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl space-y-3">
            <span className="inline-flex items-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("projects.firstRunBadge")}
            </span>
            <div className="space-y-2">
              <h2 className="text-[1.4rem] font-semibold tracking-[-0.04em] text-[var(--text-primary)]">
                {t("projects.firstRunTitle")}
              </h2>
              <p className="max-w-2xl text-sm leading-6 text-[var(--text-secondary)]">
                {t("projects.firstRunDescription")}
              </p>
            </div>
          </div>

          <div className="flex w-full flex-col items-stretch gap-2 sm:w-auto sm:flex-row sm:flex-wrap sm:items-center">
            <Button
              onClick={onOpenSample}
              className={`w-full justify-center sm:w-auto ${PROJECT_DEFAULT_BUTTON_TEXT_CLASS} ${PROJECT_PRIMARY_HOVER_CLASS}`}
            >
              {t("projects.firstRunPrimaryAction")}
            </Button>
            <Button
              variant="secondary"
              onClick={onCreateProject}
              className={`w-full justify-center sm:w-auto ${PROJECT_DEFAULT_BUTTON_TEXT_CLASS} ${PROJECT_GHOST_HOVER_CLASS}`}
            >
              {t("projects.firstRunSecondaryAction")}
            </Button>
          </div>
        </div>

        <p className="text-sm leading-6 text-[var(--text-secondary)]">
          {t("projects.firstRunFootnote")}
        </p>
      </Surface>

      <div className="grid gap-4 md:grid-cols-3">
        <WelcomePillar
          title={t("projects.firstRunTemplatesTitle")}
          description={t("projects.firstRunTemplatesDescription")}
        />
        <WelcomePillar
          title={t("projects.firstRunOperationsTitle")}
          description={t("projects.firstRunOperationsDescription")}
        />
        <WelcomePillar
          title={t("projects.firstRunGovernanceTitle")}
          description={t("projects.firstRunGovernanceDescription")}
        />
      </div>

      <p className="text-center text-xs text-[var(--text-tertiary)]">
        {t("projects.firstRunAfterSample")}
      </p>
    </div>
  );
}

function WelcomePillar({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <Surface tone="muted" padding="compact" className="text-left shadow-none">
      <h3 className="text-sm font-semibold text-[var(--text-primary)]">{title}</h3>
      <p className="mt-3 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
    </Surface>
  );
}

export function ProjectsPlatformSummary({
  health,
  projectCount,
  activeProjectCount,
  activeAgentCount,
  attentionCount,
}: {
  health: PlatformHealth;
  projectCount: number;
  activeProjectCount: number;
  activeAgentCount: number;
  attentionCount: number;
}) {
  const { t } = useDashboardLanguage();
  const isOk = health.status === "ok";

  return (
    <Surface tone={isOk ? "muted" : "tint"} padding="compact" className="space-y-3">
      <div className="flex flex-col gap-3 xl:flex-row xl:items-start xl:justify-between">
        <div className="max-w-3xl">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("projects.platformStatus")}
            </p>
            <StatusBadge
              label={isOk ? t("projects.healthy") : t("projects.needsReview")}
              tone={isOk ? "success" : "warning"}
            />
          </div>
          <h2 className="mt-2 text-[1rem] font-semibold text-[var(--text-primary)]">{t("projects.currentHealth")}</h2>
          <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
            {formatPlatformStatusDescription(t, projectCount, health.db)}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-[var(--text-secondary)]">
            <span>{formatActiveProjectSummary(t, activeProjectCount)}</span>
            <span className="text-[var(--border-strong)]">/</span>
            <span>{formatAttentionSummary(t, attentionCount)}</span>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 xl:max-w-[28rem] xl:justify-end">
          <ProjectsStatusPill label="DB" value={health.db} />
          <ProjectsStatusPill label={t("projects.activeAgents")} value={String(activeAgentCount)} />
          <ProjectsStatusPill label={t("route.projects")} value={String(projectCount)} />
          <ProjectsStatusPill label={t("projects.needsReview")} value={String(attentionCount)} />
        </div>
      </div>
    </Surface>
  );
}

function ProjectsStatusPill({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="inline-flex min-h-[2.75rem] items-center gap-2 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2 shadow-[var(--dashboard-shadow-soft)]">
      <span className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
        {label}
      </span>
      <span className="text-sm font-semibold text-[var(--text-primary)]">{value}</span>
    </div>
  );
}

export function ProjectsSetupGuide({
  projectsNeedingSetupCount,
  isExpanded,
  onToggleExpanded,
  onDismiss,
}: {
  projectsNeedingSetupCount: number;
  isExpanded: boolean;
  onToggleExpanded: () => void;
  onDismiss: () => void;
}) {
  const { t } = useDashboardLanguage();

  return (
    <Surface tone="muted" padding="compact" className="space-y-3">
      <div className="flex flex-col gap-3 xl:flex-row xl:items-start xl:justify-between">
        <div className="max-w-3xl">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("projects.setupChecklist")}
            </p>
            <span className="inline-flex h-7 items-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 text-[0.78rem] font-medium text-[var(--text-primary)] shadow-[var(--dashboard-shadow-soft)]">
              {formatSetupGuideProjectCountLabel(t, projectsNeedingSetupCount)}
            </span>
          </div>
          <h2 className="mt-2 text-[1rem] font-semibold text-[var(--text-primary)]">{t("projects.afterProjectCreation")}</h2>
          <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
            {t("projects.setupGuideDescription")}
          </p>
        </div>

        <div className="flex flex-wrap gap-2 xl:justify-end">
          <Button
            variant="secondary"
            size="sm"
            onClick={onToggleExpanded}
          >
            {isExpanded ? t("projects.hideSetupChecklist") : t("projects.showSetupChecklist")}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={onDismiss}
          >
            {t("projects.dismissSetupChecklist")}
          </Button>
        </div>
      </div>

      {isExpanded ? (
        <div className="grid gap-3 md:grid-cols-3">
          <ProjectStepCard
            step="1"
            title={t("projects.stepOneTitle")}
            description={t("projects.stepOneDescription")}
          />
          <ProjectStepCard
            step="2"
            title={t("projects.stepTwoTitle")}
            description={t("projects.stepTwoDescription")}
          />
          <ProjectStepCard
            step="3"
            title={t("projects.stepThreeTitle")}
            description={t("projects.stepThreeDescription")}
          />
        </div>
      ) : null}
    </Surface>
  );
}

function ProjectStepCard({
  step,
  title,
  description,
}: {
  step: string;
  title: string;
  description: string;
}) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
      <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
        {step}
      </div>
      <div className="mt-1.5 text-sm font-semibold text-[var(--text-primary)]">{title}</div>
      <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
    </div>
  );
}

function ProjectsMiniKpi({
  label,
  value,
  compact = false,
}: {
  label: string;
  value: string;
  compact?: boolean;
}) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
      <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
        {label}
      </div>
      <div className={compact ? "mt-2 text-[1.05rem] font-semibold text-[var(--text-primary)]" : "mt-2 text-[1.2rem] font-semibold text-[var(--text-primary)]"}>
        {value}
      </div>
    </div>
  );
}

function NewProjectModal({
  open,
  onClose,
  templateOptions,
  templateName,
  setTemplateName,
  projectName,
  setProjectName,
  keywordsRaw,
  setKeywordsRaw,
  createSource,
  formError,
  isPending,
  onSubmit,
  sampleCreateDraft,
}: {
  open: boolean;
  onClose: () => void;
  templateOptions: { value: string; label: string }[];
  templateName: string | null;
  setTemplateName: (value: string | null) => void;
  projectName: string;
  setProjectName: (value: string) => void;
  keywordsRaw: string;
  setKeywordsRaw: (value: string) => void;
  createSource: ProjectCreateSource;
  formError: string;
  isPending: boolean;
  onSubmit: (event?: React.FormEvent) => void;
  sampleCreateDraft: SampleProjectCreateDraft | null;
}) {
  const { t } = useDashboardLanguage();

  return (
    <Modal
      open={open}
      title={createSource === "sample" ? t("projects.sampleCreateTitle") : t("projects.modalTitle")}
      description={createSource === "sample" ? t("projects.sampleCreateDescription", { sampleName: sampleCreateDraft?.template.name ?? "" }) : t("projects.modalDescription")}
      onClose={onClose}
      footer={(
        <>
          <Button
            variant="secondary"
            onClick={onClose}
            disabled={isPending}
            className={`${PROJECT_DEFAULT_BUTTON_TEXT_CLASS} ${PROJECT_GHOST_HOVER_CLASS}`}
          >
            {t("projects.cancel")}
          </Button>
          <Button
            type="submit"
            form="create-project-form"
            disabled={isPending || !projectName.trim()}
            className={`${PROJECT_DEFAULT_BUTTON_TEXT_CLASS} ${PROJECT_PRIMARY_HOVER_CLASS}`}
          >
            {isPending ? t("projects.creating") : t("projects.createProject")}
          </Button>
        </>
      )}
    >
      {formError ? (
        <div className="mb-4 rounded-[1rem] border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
          {formError}
        </div>
      ) : null}

      {createSource === "sample" && sampleCreateDraft ? (
        <Surface tone="tint" padding="compact" className="mb-4 space-y-2 shadow-none">
          <p className="text-sm font-medium text-[var(--text-primary)]">{sampleCreateDraft.template.name}</p>
          <p className="text-sm leading-6 text-[var(--text-secondary)]">
            {t("projects.sampleCreateDescription", { sampleName: sampleCreateDraft.template.name })}
          </p>
        </Surface>
      ) : null}

      <form id="create-project-form" onSubmit={onSubmit} className="space-y-4">
        <ProjectCreateFields
          templateOptions={templateOptions}
          templateName={templateName}
          setTemplateName={setTemplateName}
          projectName={projectName}
          setProjectName={setProjectName}
          keywordsRaw={keywordsRaw}
          setKeywordsRaw={setKeywordsRaw}
          autoFocus
        />
      </form>
    </Modal>
  );
}

function ProjectCreateFields({
  templateOptions,
  templateName,
  setTemplateName,
  projectName,
  setProjectName,
  keywordsRaw,
  setKeywordsRaw,
  compact = false,
  autoFocus = false,
}: {
  templateOptions: { value: string; label: string }[];
  templateName: string | null;
  setTemplateName: (value: string | null) => void;
  projectName: string;
  setProjectName: (value: string) => void;
  keywordsRaw: string;
  setKeywordsRaw: (value: string) => void;
  compact?: boolean;
  autoFocus?: boolean;
}) {
  const { t } = useDashboardLanguage();
  const fieldClassName = compact
    ? "w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2.5 text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
    : "w-full rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2.5 text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none";

  return (
    <>
      <label className="block">
        <span className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
          {t("projects.template")}
        </span>
        <select
          value={templateName ?? ""}
          onChange={(event) => setTemplateName(event.target.value || null)}
          className={fieldClassName}
        >
          {templateOptions.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>

      <label className="block">
        <span className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
          {t("projects.projectName")}
        </span>
        <input
          type="text"
          value={projectName}
          onChange={(event) => setProjectName(event.target.value)}
          placeholder={t("projects.projectNamePlaceholder")}
          autoFocus={autoFocus}
          className={fieldClassName}
        />
      </label>

      <label className="block">
        <span className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
          {t("projects.keywords")}
        </span>
        <input
          type="text"
          value={keywordsRaw}
          onChange={(event) => setKeywordsRaw(event.target.value)}
          placeholder={t("projects.keywordsPlaceholder")}
          className={fieldClassName}
        />
      </label>
    </>
  );
}

function countEstimatedActiveAgents(project: ProjectSummary) {
  let count = 0;

  if (project.keeper_status === "active") {
    count += 1;
  }

  count += project.scout_count;

  if (project.pipeline_status === "running") {
    count += 1;
  }

  return count;
}

function projectNeedsSetup(project: ProjectSummary) {
  return project.keeper_status !== "active";
}

export function shouldShowProjectsSetupGuide(
  projects: ProjectSummary[],
  dismissedAt: string | null,
) {
  if (projects.length === 0 || !projects.some((project) => projectNeedsSetup(project))) {
    return false;
  }

  const latestProjectCreatedAt = projects[0]?.created_at ?? null;
  return !isProjectsSetupGuideDismissed(dismissedAt, latestProjectCreatedAt);
}

export function isProjectsSetupGuideDismissed(
  dismissedAt: string | null,
  latestProjectCreatedAt: string | null,
) {
  if (dismissedAt == null || latestProjectCreatedAt == null) {
    return false;
  }

  const dismissedTime = Date.parse(dismissedAt);
  const latestProjectTime = Date.parse(latestProjectCreatedAt);
  if (Number.isNaN(dismissedTime) || Number.isNaN(latestProjectTime)) {
    return false;
  }

  return latestProjectTime <= dismissedTime;
}

function readProjectsSetupGuideDismissedAt(storage: Storage) {
  const value = storage.getItem(PROJECTS_SETUP_GUIDE_STORAGE_KEY);
  return value && value.length > 0 ? value : null;
}

function writeProjectsSetupGuideDismissedAt(storage: Storage, value: string) {
  storage.setItem(PROJECTS_SETUP_GUIDE_STORAGE_KEY, value);
}

function formatProjectCountLabel(t: ReturnType<typeof useDashboardLanguage>["t"], count: number) {
  if (count === 1) {
    return t("projects.projectCountSingular", { count });
  }

  return t("projects.projectCountPlural", { count });
}

function formatPlatformStatusDescription(
  t: ReturnType<typeof useDashboardLanguage>["t"],
  projectCount: number,
  db: string,
) {
  return t("projects.platformStatusDescription", {
    db,
    projectCountLabel: formatProjectCountLabel(t, projectCount),
  });
}

function formatActiveProjectSummary(t: ReturnType<typeof useDashboardLanguage>["t"], count: number) {
  return t("projects.activeSummary", { count });
}

function formatAttentionSummary(t: ReturnType<typeof useDashboardLanguage>["t"], count: number) {
  return t("projects.attentionSummary", { count });
}

function formatSetupGuideProjectCountLabel(
  t: ReturnType<typeof useDashboardLanguage>["t"],
  count: number,
) {
  if (count === 1) {
    return t("projects.setupGuideNeedsSetupSingular", { count });
  }

  return t("projects.setupGuideNeedsSetupPlural", { count });
}
