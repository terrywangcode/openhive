"use client";

import { type ReactNode, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { ConsoleSectionDirectory } from "@/components/console-section-directory";
import { ProjectReadOnlyBanner } from "@/components/project-read-only-banner";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { CheckboxCard } from "@/components/ui/checkbox-card";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { TextField } from "@/components/ui/text-field";
import { cx } from "@/components/ui/cx";
import { ProjectExtensionEntitlementSection } from "@/components/project-extension-entitlement-section";
import { buildOverrideOptionsWithTranslator, buildProfileOptionsWithTranslator } from "@/lib/ai-settings";
import { ApiError, channelsApi, projectsApi, scoutsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type {
  ChannelInfo,
  CreateScoutRequest,
  EffectiveAISettingsGroup,
  EffectiveAgentAISettings,
  ProjectAISettingsResponse,
  ScoutInfo,
  UpdateScoutRequest,
} from "@/types/api";
import { ProjectExtensionOperationsSection } from "./project-extension-operations-section";
import { ProjectConnectorSettingsSection } from "./project-connector-settings-section";
import { ProjectEntityRegistrySettingsSection } from "./project-entity-registry-settings-section";
import { ProjectOperationalActionSettingsSection } from "./project-operational-action-settings-section";
import { ProjectSkillGovernanceSection } from "./project-skill-governance-section";

const FORM_TEXTAREA_CLASS =
  "w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3.5 py-2.5 text-sm text-[var(--text-primary)] transition outline-none hover:border-[var(--border-strong)] focus:border-[var(--border-strong)] focus:bg-[#fbfbf9] focus:shadow-[0_0_0_3px_rgba(17,23,20,0.04)]";

const DANGER_GHOST_BUTTON_CLASS =
  "text-[var(--danger-primary)] hover:border-[color:color-mix(in_srgb,var(--danger-primary)_18%,white_82%)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger-primary)]";

export default function ProjectSettingsPage() {
  const params = useParams();
  const projectId = params.id as string;
  const { t } = useDashboardLanguage();
  const { user, isLoading: authLoading } = useAuth();
  const isAdmin = user?.role === "admin";

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
  });

  const archived = project?.status === "archived";

  const { data: channels, isPending: channelsPending, error: channelsError } = useQuery({
    queryKey: ["project-channels", projectId],
    queryFn: () => channelsApi.list(projectId),
    enabled: !!project && !archived,
  });

  if (authLoading || projectPending || (!archived && channelsPending)) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{t("projectSettings.page.loading")}</div>
      </div>
    );
  }

  if ((!archived && channelsError) || projectError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">{t("projectSettings.page.failed")}</div>
      </div>
    );
  }

  const scouts = project.scouts ?? [];
  const directoryItems = [
    {
      id: "configuration-status",
      title: t("projectSettings.setup.title"),
      description: t("projectSettings.setup.description"),
    },
    {
      id: "project-ai-settings",
      title: t("projectSettings.ai.title"),
      description: t("projectSettings.ai.description"),
    },
    {
      id: isAdmin ? "project-extension-grants" : "project-extension-operations",
      title: isAdmin ? t("projectSettings.extensionGrants.title") : t("projectSettings.extensions.title"),
      description: isAdmin ? t("projectSettings.extensionGrants.description") : t("projectSettings.extensions.description"),
    },
    ...(isAdmin ? [{
      id: "project-skill-governance",
      title: t("projectSettings.skills.title"),
      description: t("projectSettings.skills.description"),
    }, {
      id: "project-operational-actions",
      title: t("projectSettings.operationalActions.title"),
      description: t("projectSettings.operationalActions.description"),
    }, {
      id: "project-connectors",
      title: t("projectSettings.connectors.title"),
      description: t("projectSettings.connectors.description"),
    }, {
      id: "project-entities",
      title: t("projectSettings.entities.title"),
      description: t("projectSettings.entities.description"),
    }] : []),
    {
      id: "project-channels",
      title: t("projectSettings.channels.title"),
      description: t("projectSettings.channels.description"),
    },
    {
      id: "project-scouts",
      title: t("projectSettings.scouts.title"),
      description: t("projectSettings.scouts.description"),
    },
  ];

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle={t("projectSettings.page.subtitle")}
    >
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSettings.page.title")}</h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          {t("projectSettings.page.description")}
        </p>
      </div>

      {archived ? (
        <ProjectReadOnlyBanner
          projectId={projectId}
          title={t("projectSettings.page.archivedBannerTitle")}
          description={t("projectSettings.page.archivedBannerDescription")}
          actions={
            <>
              <ActionLink href={`/projects/${projectId}`} variant="subtle">{t("projectSettings.page.archivedOpenOverview")}</ActionLink>
              <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="accent">{t("projectSettings.page.archivedOpenAudit")}</ActionLink>
            </>
          }
        />
      ) : null}

      <ConsoleSectionDirectory
        title={t("projectSettings.directory.title")}
        description={t("projectSettings.directory.description")}
        items={directoryItems}
      />

      {archived ? (
        <ArchivedSettingsReadOnlySections
          projectId={projectId}
          showSkillGovernance={isAdmin}
        />
      ) : (
        <>
          <ProjectSetupStatus
            projectId={projectId}
            channels={channels ?? []}
            scouts={scouts}
          />

          <ProjectAiSettingsSection projectId={projectId} />

          {isAdmin ? (
            <>
              <MobileCollapsedSettingsSection
                id="project-extension-grants"
                title={t("projectSettings.extensionGrants.title")}
                description={t("projectSettings.extensionGrants.description")}
              >
                <ProjectExtensionEntitlementSection projectId={projectId} project={project} surfaceId={undefined} />
              </MobileCollapsedSettingsSection>
              <MobileCollapsedSettingsSection
                id="project-skill-governance"
                title={t("projectSettings.skills.title")}
                description={t("projectSettings.skills.description")}
              >
                <ProjectSkillGovernanceSection projectId={projectId} project={project} surfaceId={undefined} />
              </MobileCollapsedSettingsSection>
              <MobileCollapsedSettingsSection
                id="project-operational-actions"
                title={t("projectSettings.operationalActions.title")}
                description={t("projectSettings.operationalActions.description")}
              >
                <ProjectOperationalActionSettingsSection projectId={projectId} surfaceId={undefined} />
              </MobileCollapsedSettingsSection>
              <MobileCollapsedSettingsSection
                id="project-connectors"
                title={t("projectSettings.connectors.title")}
                description={t("projectSettings.connectors.description")}
              >
                <ProjectConnectorSettingsSection projectId={projectId} surfaceId={undefined} />
              </MobileCollapsedSettingsSection>
              <MobileCollapsedSettingsSection
                id="project-entities"
                title={t("projectSettings.entities.title")}
                description={t("projectSettings.entities.description")}
              >
                <ProjectEntityRegistrySettingsSection projectId={projectId} surfaceId={undefined} />
              </MobileCollapsedSettingsSection>
            </>
          ) : (
            <ProjectExtensionOperationsSection projectId={projectId} project={project} />
          )}

          <div className="grid gap-6 xl:grid-cols-[1.05fr_0.95fr]">
            <ChannelsSection projectId={projectId} channels={channels ?? []} scouts={scouts} />
            <ScoutsSection projectId={projectId} channels={channels ?? []} scouts={scouts} />
          </div>
        </>
      )}
    </ProjectWorkspaceShell>
  );
}

function MobileCollapsedSettingsSection({
  id,
  title,
  description,
  children,
}: {
  id: string;
  title: string;
  description: string;
  children: ReactNode;
}) {
  const { t } = useDashboardLanguage();
  const storageKey = `openhive:settings-section:${id}`;
  const [open, setOpen] = useState(() => {
    if (typeof window === "undefined") {
      return false;
    }
    return window.localStorage.getItem(storageKey) === "open" || window.location.hash === `#${id}`;
  });

  useEffect(() => {
    if (window.location.hash === `#${id}`) {
      window.localStorage.setItem(storageKey, "open");
    }
    const openFromHash = () => {
      if (window.location.hash === `#${id}`) {
        setOpen(true);
        window.localStorage.setItem(storageKey, "open");
      }
    };
    window.addEventListener("hashchange", openFromHash);
    return () => window.removeEventListener("hashchange", openFromHash);
  }, [id, storageKey]);

  function toggleOpen() {
    setOpen((current) => {
      const next = !current;
      window.localStorage.setItem(storageKey, next ? "open" : "closed");
      return next;
    });
  }

  return (
    <section id={id} className="space-y-3 scroll-mt-4 md:contents">
      <div className="rounded-[1.1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-3 shadow-[var(--dashboard-shadow-soft)] md:hidden">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={`${id}-body`}
          onClick={toggleOpen}
          className="flex min-h-11 w-full cursor-pointer items-center justify-between gap-3 text-left"
        >
          <span className="min-w-0">
            <span className="block text-sm font-semibold text-[var(--text-primary)]">{title}</span>
            <span className="mt-1 line-clamp-2 block text-xs leading-5 text-[var(--text-secondary)]">{description}</span>
          </span>
          <span className="inline-flex h-9 shrink-0 items-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 text-xs font-medium text-[var(--text-secondary)]">
            {open ? t("projectSettings.mobileCollapse.hide") : t("app.more")}
          </span>
        </button>
      </div>
      <div id={`${id}-body`} className={cx(open ? "block" : "hidden", "md:block")}>
        {children}
      </div>
    </section>
  );
}

function ArchivedSettingsReadOnlySections({
  projectId,
  showSkillGovernance,
}: {
  projectId: string;
  showSkillGovernance: boolean;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div className="space-y-6">
      <ReadOnlySettingsSection
        id="configuration-status"
        title={t("projectSettings.setup.title")}
        description={t("projectSettings.setup.description")}
        note={t("projectSettings.page.archivedSetupNote")}
        actions={(
          <>
            <ActionLink href={`/projects/${projectId}`} variant="subtle">{t("projectSettings.page.archivedOpenOverview")}</ActionLink>
            <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle">{t("projectOverview.reviewQueue.detail.openSessions")}</ActionLink>
          </>
        )}
      />
      <ReadOnlySettingsSection
        id="project-ai-settings"
        title={t("projectSettings.ai.title")}
        description={t("projectSettings.ai.description")}
        note={t("projectSettings.page.archivedAiNote")}
        actions={<ActionLink href={`/projects/${projectId}/runs`} variant="subtle">{t("workspace.tabs.runs")}</ActionLink>}
      />
      <ReadOnlySettingsSection
        id={showSkillGovernance ? "project-extension-grants" : "project-extension-operations"}
        title={showSkillGovernance ? t("projectSettings.extensionGrants.title") : t("projectSettings.extensions.title")}
        description={showSkillGovernance ? t("projectSettings.extensionGrants.description") : t("projectSettings.extensions.description")}
        note={t("projectSettings.page.archivedExtensionsNote")}
        actions={<ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("projectSettings.page.archivedOpenAudit")}</ActionLink>}
      />
      {showSkillGovernance ? (
        <>
          <ReadOnlySettingsSection
            id="project-skill-governance"
            title={t("projectSettings.skills.title")}
            description={t("projectSettings.skills.description")}
            note={t("projectSettings.page.archivedSkillsNote")}
            actions={<ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("projectSettings.page.archivedOpenAudit")}</ActionLink>}
          />
          <ReadOnlySettingsSection
            id="project-operational-actions"
            title={t("projectSettings.operationalActions.title")}
            description={t("projectSettings.operationalActions.description")}
            note={t("projectSettings.page.archivedOperationalActionsNote")}
            actions={<ActionLink href={`/projects/${projectId}/action-inbox`} variant="subtle">{t("workspace.tabs.exceptions")}</ActionLink>}
          />
          <ReadOnlySettingsSection
            id="project-connectors"
            title={t("projectSettings.connectors.title")}
            description={t("projectSettings.connectors.description")}
            note={t("projectSettings.page.archivedConnectorsNote")}
            actions={<ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("projectSettings.page.archivedOpenAudit")}</ActionLink>}
          />
          <ReadOnlySettingsSection
            id="project-entities"
            title={t("projectSettings.entities.title")}
            description={t("projectSettings.entities.description")}
            note={t("projectSettings.page.archivedEntitiesNote")}
            actions={<ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("projectSettings.page.archivedOpenAudit")}</ActionLink>}
          />
        </>
      ) : null}
      <div className="grid gap-6 xl:grid-cols-[1.05fr_0.95fr]">
        <ReadOnlySettingsSection
          id="project-channels"
          title={t("projectSettings.channels.title")}
          description={t("projectSettings.channels.description")}
          note={t("projectSettings.page.archivedChannelsNote")}
        />
        <ReadOnlySettingsSection
          id="project-scouts"
          title={t("projectSettings.scouts.title")}
          description={t("projectSettings.scouts.description")}
          note={t("projectSettings.page.archivedScoutsNote")}
        />
      </div>
    </div>
  );
}

function ReadOnlySettingsSection({
  id,
  title,
  description,
  note,
  actions,
}: {
  id: string;
  title: string;
  description: string;
  note: string;
  actions?: ReactNode;
}) {
  return (
    <Surface id={id} className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-3xl">
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">{description}</p>
        </div>
        {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
      </div>
      <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-4 text-sm leading-6 text-[var(--text-secondary)]">
        {note}
      </div>
    </Surface>
  );
}

function ProjectSetupStatus({
  projectId,
  channels,
  scouts,
}: {
  projectId: string;
  channels: ChannelInfo[];
  scouts: ScoutInfo[];
}) {
  const { t } = useDashboardLanguage();
  const hasChannels = channels.length > 0;
  const hasKeeperChannel = channels.some((channel) => channel.is_keeper);
  const nextStepHref = hasKeeperChannel
    ? `/projects/${projectId}#keeper-pairing`
    : `/projects/${projectId}`;

  return (
    <Surface id="configuration-status" tone="tint" className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSettings.setup.title")}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t("projectSettings.setup.description")}
          </p>
        </div>
        <ActionLink
          href={nextStepHref}
          variant="accent"
          className="min-w-[11.75rem] justify-center"
        >
          {hasKeeperChannel ? t("projectSettings.setup.returnKeeperPairing") : t("projectSettings.setup.returnOverview")}
        </ActionLink>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-3">
        <SetupStatusCard
          title={t("projectSettings.setup.stepChannelTitle")}
          status={hasChannels ? "complete" : "action"}
          description={
            hasChannels
              ? t(channels.length === 1 ? "projectSettings.setup.channelsConfiguredSingular" : "projectSettings.setup.channelsConfiguredPlural", { count: channels.length })
              : t("projectSettings.setup.channelRequired")
          }
        />
        <SetupStatusCard
          title={t("projectSettings.setup.stepKeeperTitle")}
          status={hasKeeperChannel ? "complete" : "action"}
          description={
            hasKeeperChannel
              ? t("projectSettings.setup.keeperReady")
              : t("projectSettings.setup.keeperRequired")
          }
        />
        <SetupStatusCard
          title={t("projectSettings.setup.stepNextTitle")}
          status={hasKeeperChannel ? "ready" : "upcoming"}
          description={
            hasKeeperChannel
              ? t("projectSettings.setup.nextReady")
              : scouts.length > 0
                ? t("projectSettings.setup.nextWaitWithScouts")
                : t("projectSettings.setup.nextWaitWithoutScouts")
          }
        />
      </div>

      <p className="text-xs text-[var(--text-secondary)]">
        {t("projectSettings.setup.footer")}
      </p>
    </Surface>
  );
}

function SetupStatusCard({
  title,
  description,
  status,
}: {
  title: string;
  description: string;
  status: "complete" | "action" | "ready" | "upcoming";
}) {
  const { t } = useDashboardLanguage();
  const tones = {
    complete: "border-emerald-200 bg-emerald-50 text-emerald-800",
    action: "border-amber-200 bg-amber-50 text-amber-800",
    ready: "border-blue-200 bg-blue-50 text-blue-800",
    upcoming: "border-slate-200 bg-white text-slate-700",
  } as const;

  return (
    <div className={`rounded-xl border p-4 ${tones[status]}`}>
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-semibold">{title}</h3>
        <span className="rounded-full border border-current/20 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide">
          {t(`projectSettings.setup.status.${status}` as const)}
        </span>
      </div>
      <p className="mt-3 text-sm leading-6 text-current/90">{description}</p>
    </div>
  );
}

function ProjectAiSettingsSection({
  projectId,
}: {
  projectId: string;
}) {
  const queryClient = useQueryClient();
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [draft, setDraft] = useState<ProjectAISettingsResponse["settings"] | null>(null);
  const { t } = useDashboardLanguage();

  const settingsQuery = useQuery({
    queryKey: ["project-ai-settings", projectId],
    queryFn: () => projectsApi.getAiSettings(projectId),
  });

  const effectiveSummaryQuery = useQuery({
    queryKey: ["project-ai-effective-summary", projectId],
    queryFn: () => projectsApi.getEffectiveAiSettingsSummary(projectId),
    enabled: !!settingsQuery.data,
    retry: (failureCount, error) => !(error instanceof ApiError && error.status === 429) && failureCount < 1,
  });

  const settings = settingsQuery.data;
  const form = draft ?? settings?.settings ?? null;
  const isDirty = draft !== null && JSON.stringify(draft) !== JSON.stringify(settings?.settings ?? null);

  const saveMutation = useMutation({
    mutationFn: (payload: ProjectAISettingsResponse["settings"]) => projectsApi.updateAiSettings(projectId, payload),
    onSuccess: async (data) => {
      setDraft(data.settings);
      setSaveNotice(t("projectSettings.ai.saved"));
      queryClient.setQueryData(["project-ai-settings", projectId], data);
      await queryClient.invalidateQueries({ queryKey: ["project-ai-settings", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["project-ai-effective-summary", projectId] });
    },
  });

  if (!settings || !form) {
    return (
      <Surface className="space-y-3">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSettings.ai.title")}</h2>
        <div className="text-sm text-[var(--text-secondary)]">{t("projectSettings.ai.loading")}</div>
      </Surface>
    );
  }

  const profileOptions = buildProfileOptionsWithTranslator(settings.available_profiles ?? {}, t);
  const roleOverrideOptions = buildOverrideOptionsWithTranslator(
    settings.available_profiles ?? {},
    t("projectSettings.ai.inheritProjectDefault"),
    t,
  );
  const effectiveSummary = effectiveSummaryQuery.data;
  const scoutGroups = effectiveSummary?.scout_groups ?? [];
  const scoutExceptions = effectiveSummary?.scout_exceptions ?? [];
  const scoutTotal = effectiveSummary?.scout_total ?? 0;

  const toggleAllowedProfile = (profileName: string) => {
    setDraft((current) => {
      const base = current ?? form;
      if (!base) {
        return current;
      }
      const hasProfile = base.allowed_profiles?.includes(profileName) ?? false;
      const nextAllowed = hasProfile
        ? (base.allowed_profiles ?? []).filter((name) => name !== profileName)
        : [...(base.allowed_profiles ?? []), profileName];
      const normalizedAllowed = nextAllowed.length > 0 ? nextAllowed : [base.default_profile];
      const nextDefault = normalizedAllowed.includes(base.default_profile)
        ? base.default_profile
        : normalizedAllowed[0] ?? profileName;
      return {
        ...base,
        default_profile: nextDefault,
        allowed_profiles: normalizedAllowed,
      };
    });
  };

  const updateRoleOverride = (role: "keeper" | "scout", value: string) => {
    setDraft((current) => {
      const base = current ?? form;
      if (!base) {
        return current;
      }
      return {
        ...base,
        role_overrides: {
          ...(base.role_overrides ?? {}),
          [role]: value ? { profile: value } : null,
        },
      };
    });
  };

  return (
    <Surface id="project-ai-settings" className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSettings.ai.title")}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t("projectSettings.ai.description")}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone="neutral">{t("projectSettings.ai.allowedProfilesCount", { count: form.allowed_profiles?.length ?? 0 })}</Chip>
          <Button
            variant={isDirty ? "primary" : "secondary"}
            onClick={() => saveMutation.mutate(form)}
            disabled={!isDirty || saveMutation.isPending}
          >
            {saveMutation.isPending ? t("projectSettings.ai.saving") : t("projectSettings.ai.save")}
          </Button>
        </div>
      </div>

      {saveNotice ? (
        <div className="rounded-[1rem] border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {saveNotice}
        </div>
      ) : null}
      {saveMutation.error instanceof ApiError ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {saveMutation.error.message}
        </div>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[1fr_1fr]">
        <Surface tone="muted" className="space-y-4">
          <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("projectSettings.ai.defaultsTitle")}</h3>
          <div className="grid gap-4 md:grid-cols-2">
            <SelectField
              label={t("projectSettings.ai.defaultProfile")}
              options={profileOptions.filter((option) => form.allowed_profiles?.includes(option.value))}
              value={form.default_profile}
              onChange={(event) =>
                setDraft((current) => {
                  const base = current ?? form;
                  return base ? { ...base, default_profile: event.target.value } : current;
                })
              }
              helperText={t("projectSettings.ai.defaultProfileHelper")}
            />
            <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
              <div className="text-sm font-semibold text-[var(--text-primary)]">{t("projectSettings.ai.platformDefault")}</div>
              <p className="mt-1 text-xs text-[var(--text-tertiary)]">
                {t("projectSettings.ai.platformDefaultLabel", { profile: settings.platform_default_profile })}
              </p>
            </div>
            <SelectField
              label={t("projectSettings.ai.keeperOverride")}
              options={roleOverrideOptions.filter((option) => !option.value || form.allowed_profiles?.includes(option.value))}
              value={form.role_overrides?.keeper?.profile ?? ""}
              onChange={(event) => updateRoleOverride("keeper", event.target.value)}
              helperText={t("projectSettings.ai.keeperOverrideHelper")}
            />
            <SelectField
              label={t("projectSettings.ai.scoutOverride")}
              options={roleOverrideOptions.filter((option) => !option.value || form.allowed_profiles?.includes(option.value))}
              value={form.role_overrides?.scout?.profile ?? ""}
              onChange={(event) => updateRoleOverride("scout", event.target.value)}
              helperText={t("projectSettings.ai.scoutOverrideHelper")}
            />
          </div>
        </Surface>

        <Surface tone="muted" className="space-y-4">
          <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("projectSettings.ai.allowedProfilesTitle")}</h3>
          <p className="text-sm text-[var(--text-secondary)]">
            {t("projectSettings.ai.allowedProfilesDescription")}
          </p>
          <div className="grid gap-3">
            {Object.entries(settings.available_profiles ?? {}).map(([profileName, profile]) => {
              const checked = form.allowed_profiles?.includes(profileName) ?? false;
              return (
                <CheckboxCard
                  key={profileName}
                  checked={checked}
                  onChange={() => toggleAllowedProfile(profileName)}
                >
                  <>
                    <div className="text-sm font-semibold text-[var(--text-primary)]">{profileName}</div>
                    <div className="mt-1 text-xs text-[var(--text-tertiary)]">{summarizeProjectProfile(profileName, profile, t)}</div>
                  </>
                </CheckboxCard>
              );
            })}
          </div>
        </Surface>
      </div>

      <MobileCollapsedSettingsSection
        id="project-ai-effective-runtime"
        title={t("projectSettings.ai.effectiveRuntime")}
        description={t("projectSettings.ai.sourceChainVisible")}
      >
        <Surface tone="muted" className="space-y-4">
          <div className="flex items-center justify-between gap-3">
            <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("projectSettings.ai.effectiveRuntime")}</h3>
            <Chip tone="neutral">{t("projectSettings.ai.sourceChainVisible")}</Chip>
          </div>
          {effectiveSummaryQuery.isPending ? (
            <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3 text-sm text-[var(--text-secondary)]">
              {t("projectSettings.ai.summaryLoading")}
            </div>
          ) : null}
          {effectiveSummaryQuery.error ? (
            <div className="rounded-[1rem] border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700">
              {t("projectSettings.ai.summaryUnavailable")}
            </div>
          ) : null}
          {effectiveSummary ? (
            <div className="grid gap-4 xl:grid-cols-2">
              {effectiveSummary.keeper ? (
                <EffectiveAgentSettingsCard
                  title={t("projectSettings.ai.role.keeper")}
                  item={effectiveSummary.keeper}
                />
              ) : null}
              <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold text-[var(--text-primary)]">{t("projectSettings.ai.scoutSummaryTitle")}</div>
                    <div className="mt-1 text-xs text-[var(--text-tertiary)]">
                      {t("projectSettings.ai.scoutTotal", { count: scoutTotal })}
                    </div>
                  </div>
                  <Chip tone={scoutExceptions.length > 0 ? "accent" : "neutral"}>
                    {t("projectSettings.ai.exceptionCount", { count: scoutExceptions.length })}
                  </Chip>
                </div>
                <div className="mt-4 space-y-3">
                  {scoutGroups.map((group) => (
                    <EffectiveSettingsGroupRow
                      key={`${group.role}-${group.effective_source}-${group.effective_profile}-${group.llm_config.model}-${group.llm_config.provider ?? "auto"}`}
                      group={group}
                    />
                  ))}
                </div>
              </div>
              <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4 xl:col-span-2">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold text-[var(--text-primary)]">{t("projectSettings.ai.exceptionsTitle")}</div>
                    <div className="mt-1 text-xs text-[var(--text-tertiary)]">{t("projectSettings.ai.exceptionsDescription")}</div>
                  </div>
                  <Chip tone="neutral">{t("projectSettings.ai.exceptionCount", { count: scoutExceptions.length })}</Chip>
                </div>
                {scoutExceptions.length > 0 ? (
                  <div className="mt-4 grid gap-3 xl:grid-cols-2">
                    {scoutExceptions.map((item) => (
                      <EffectiveAgentSettingsCard key={item.agent_id} title={item.agent_id} item={item} compact />
                    ))}
                  </div>
                ) : (
                  <div className="mt-4 rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-2 text-sm text-[var(--text-secondary)]">
                    {t("projectSettings.ai.exceptionsEmpty")}
                  </div>
                )}
              </div>
            </div>
          ) : null}
        </Surface>
      </MobileCollapsedSettingsSection>
    </Surface>
  );
}

function EffectiveAgentSettingsCard({
  title,
  item,
  compact = false,
}: {
  title: string;
  item: EffectiveAgentAISettings;
  compact?: boolean;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="break-all text-sm font-semibold text-[var(--text-primary)]">{title}</div>
          <div className="mt-1 text-xs text-[var(--text-tertiary)]">
            {t("projectSettings.ai.effectiveProfile", { profile: item.effective_profile })}
          </div>
        </div>
        <Chip tone="accent">{getProjectAiSourceLabel(item.effective_source, t)}</Chip>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <EffectiveRuntimeField label={t("projectSettings.ai.model")} value={item.llm_config.model} />
        <EffectiveRuntimeField label={t("projectSettings.ai.provider")} value={item.llm_config.provider ?? t("projectSettings.ai.providerAuto")} />
      </div>
      {!compact ? (
        <div className="mt-4 flex flex-wrap gap-2">
          {item.source_chain?.map((entry) => (
            <Chip key={`${item.agent_id}-${entry.layer}`} tone={entry.selected ? "accent" : "neutral"}>
              {getProjectAiSourceLabel(entry.layer, t)}: {entry.profile}
            </Chip>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function EffectiveSettingsGroupRow({ group }: { group: EffectiveAISettingsGroup }) {
  const { t } = useDashboardLanguage();

  return (
    <div className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-sm font-semibold text-[var(--text-primary)]">
          {t("projectSettings.ai.scoutGroupCount", { count: group.count })}
        </div>
        <Chip tone="neutral">{getProjectAiSourceLabel(group.effective_source, t)}</Chip>
      </div>
      <div className="mt-2 grid gap-2 sm:grid-cols-3">
        <EffectiveRuntimeField label={t("projectSettings.ai.effectiveProfileLabel")} value={group.effective_profile} />
        <EffectiveRuntimeField label={t("projectSettings.ai.model")} value={group.llm_config.model} />
        <EffectiveRuntimeField label={t("projectSettings.ai.provider")} value={group.llm_config.provider ?? t("projectSettings.ai.providerAuto")} />
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {group.source_chain?.map((entry) => (
          <Chip key={`${group.effective_source}-${group.effective_profile}-${entry.layer}`} tone={entry.selected ? "accent" : "neutral"}>
            {getProjectAiSourceLabel(entry.layer, t)}: {entry.profile}
          </Chip>
        ))}
      </div>
    </div>
  );
}

function EffectiveRuntimeField({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[0.75rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2">
      <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</div>
      <div className="mt-1 break-all text-sm font-medium text-[var(--text-primary)]">{value}</div>
    </div>
  );
}

function ChannelsSection({
  projectId,
  channels,
  scouts,
}: {
  projectId: string;
  channels: ChannelInfo[];
  scouts: ScoutInfo[];
}) {
  const [showForm, setShowForm] = useState(channels.length === 0);
  const hasKeeper = channels.some((ch) => ch.is_keeper);
  const { t } = useDashboardLanguage();

  const channelScouts = new Map<string, string[]>();
  for (const ch of channels) channelScouts.set(ch.channel_id, []);
  for (const s of scouts) {
    if (s.channel_id) channelScouts.get(s.channel_id)?.push(s.group_name);
  }

  return (
    <Surface id="project-channels" className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSettings.channels.title")}</h2>
        <span className="text-xs text-[var(--text-tertiary)]">{t("projectSettings.channels.configuredCount", { count: channels.length })}</span>
      </div>
      <p className="text-sm text-[var(--text-secondary)]">
        {t("projectSettings.channels.description")}
      </p>
      <p className="text-xs text-[var(--text-secondary)]">
        {t("projectSettings.channels.gatewayBotNote")}
      </p>

      {channels.length > 0 && !hasKeeper && (
        <div className="rounded-[1rem] border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-700">
          {t("projectSettings.channels.noKeeperWarning")}
        </div>
      )}

      {channels.length > 0 && (
        <div className="divide-y rounded-[1rem] border border-[var(--border-subtle)]">
          {channels.map((ch) => (
            <ChannelRow
              key={ch.channel_id}
              projectId={projectId}
              channel={ch}
              scoutNames={channelScouts.get(ch.channel_id) ?? []}
            />
          ))}
        </div>
      )}

      {showForm ? (
        <AddChannelForm
          projectId={projectId}
          onSuccess={() => setShowForm(false)}
          onCancel={channels.length > 0 ? () => setShowForm(false) : undefined}
        />
      ) : (
        <Button type="button" variant="ghost" size="sm" onClick={() => setShowForm(true)}>
          {t("projectSettings.channels.add")}
        </Button>
      )}
    </Surface>
  );
}

function ChannelRow({
  projectId,
  channel,
  scoutNames,
}: {
  projectId: string;
  channel: ChannelInfo;
  scoutNames: string[];
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [newAppId, setNewAppId] = useState(channel.feishu_app_id);
  const [newSecret, setNewSecret] = useState("");
  const [newLabel, setNewLabel] = useState(channel.label ?? "");
  const [error, setError] = useState("");
  const { t } = useDashboardLanguage();

  const appIdChanged = newAppId.trim() !== channel.feishu_app_id;
  const canSave = newLabel !== (channel.label ?? "") || appIdChanged || newSecret.length > 0;
  const secretRequired = appIdChanged && newSecret.length === 0;

  const update = useMutation({
    mutationFn: () =>
      channelsApi.update(projectId, channel.channel_id, {
        feishu_app_id: appIdChanged ? newAppId.trim() : undefined,
        app_secret: newSecret || undefined,
        label: newLabel || undefined,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project-channels", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      setEditing(false);
      setNewSecret("");
      setError("");
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t("projectSettings.channels.errors.updateFailed")),
  });

  const remove = useMutation({
    mutationFn: () => channelsApi.delete(projectId, channel.channel_id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project-channels", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t("projectSettings.channels.errors.deleteFailed")),
  });

  const setKeeper = useMutation({
    mutationFn: () => channelsApi.setKeeper(projectId, channel.channel_id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project-channels", projectId] });
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t("projectSettings.channels.errors.setKeeperFailed")),
  });

  if (editing) {
    return (
      <div className="space-y-3 bg-[var(--surface-panel-muted)] px-4 py-4">
        {error ? (
          <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>
        ) : null}
        <div className="grid gap-3 lg:grid-cols-3">
          <TextField
            label={t("projectSettings.channels.appId")}
            value={newAppId}
            onChange={(event) => setNewAppId(event.target.value)}
            mono
          />
          <TextField
            label={appIdChanged ? t("projectSettings.channels.appSecretRequired") : t("projectSettings.channels.appSecret")}
            type="password"
            value={newSecret}
            onChange={(event) => setNewSecret(event.target.value)}
            placeholder={appIdChanged ? t("projectSettings.channels.appSecretPlaceholderChanged") : t("projectSettings.channels.appSecretPlaceholderMasked")}
            autoComplete="off"
            mono
            helperText={appIdChanged ? t("projectSettings.channels.appSecretHelperChanged") : t("projectSettings.channels.appSecretHelperKeep")}
          />
          <TextField
            label={t("projectSettings.channels.label")}
            value={newLabel}
            onChange={(event) => setNewLabel(event.target.value)}
            placeholder={t("projectSettings.channels.labelPlaceholderCollector")}
          />
        </div>
        <div className="flex flex-wrap gap-2 pt-1">
          <Button
            size="sm"
            onClick={() => update.mutate()}
            disabled={!canSave || secretRequired || update.isPending}
          >
            {update.isPending ? t("projectSettings.channels.saving") : t("projectSettings.channels.save")}
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => {
              setEditing(false);
              setNewAppId(channel.feishu_app_id);
              setNewSecret("");
              setNewLabel(channel.label ?? "");
              setError("");
            }}
          >
            {t("projectSettings.channels.cancel")}
          </Button>
        </div>
        {secretRequired && (
          <p className="text-xs text-amber-700">{t("projectSettings.channels.secretRequiredNotice")}</p>
        )}
      </div>
    );
  }

  return (
    <div className="flex items-start justify-between gap-3 px-4 py-3.5">
      <div className="min-w-0">
        <div className="text-sm font-mono text-[var(--text-primary)]">{channel.feishu_app_id}</div>
        {channel.label ? <div className="text-xs text-[var(--text-tertiary)]">{channel.label}</div> : null}
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {channel.is_keeper ? (
            <span className="inline-flex min-h-7 items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700">
              ✓ {t("projectSettings.channels.keeperBadge")}
            </span>
          ) : (
            <Button type="button" variant="secondary" size="sm" onClick={() => setKeeper.mutate()} disabled={setKeeper.isPending}>
              {setKeeper.isPending ? t("projectSettings.channels.settingKeeper") : t("projectSettings.channels.setKeeper")}
            </Button>
          )}
          {scoutNames.map((name) => (
            <span
              key={name}
              className="inline-flex min-h-7 items-center rounded-full border border-sky-200 bg-sky-50 px-2.5 py-1 text-xs font-medium text-sky-700"
            >
              {name}
            </span>
          ))}
        </div>
        {error ? <div className="mt-1 text-xs text-[var(--danger-primary)]">{error}</div> : null}
      </div>
      <div className="mt-0.5 flex shrink-0 flex-wrap gap-2">
        <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(true)}>
          {t("projectSettings.channels.edit")}
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => remove.mutate()}
          disabled={remove.isPending}
          className={DANGER_GHOST_BUTTON_CLASS}
        >
          {remove.isPending ? t("projectSettings.channels.deleting") : t("projectSettings.channels.delete")}
        </Button>
      </div>
    </div>
  );
}

function AddChannelForm({
  projectId,
  onSuccess,
  onCancel,
}: {
  projectId: string;
  onSuccess: () => void;
  onCancel?: () => void;
}) {
  const queryClient = useQueryClient();
  const [appId, setAppId] = useState("");
  const [appSecret, setAppSecret] = useState("");
  const [label, setLabel] = useState("");
  const [error, setError] = useState("");
  const [testResult, setTestResult] = useState<{ valid: boolean; message: string } | null>(null);
  const [testing, setTesting] = useState(false);
  const { t } = useDashboardLanguage();

  const create = useMutation({
    mutationFn: () =>
      channelsApi.create(projectId, {
        feishu_app_id: appId.trim(),
        app_secret: appSecret,
        label: label.trim() || undefined,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project-channels", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      onSuccess();
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t("projectSettings.channels.errors.createFailed")),
  });

  async function handleTest() {
    if (!appId.trim() || !appSecret) return;
    setTesting(true);
    setTestResult(null);
    try {
      const result = await channelsApi.test(projectId, { app_id: appId.trim(), app_secret: appSecret });
      setTestResult(result);
    } catch {
      setTestResult({ valid: false, message: t("projectSettings.channels.testFailed") });
    } finally {
      setTesting(false);
    }
  }

  const canSave = appId.trim().length > 0 && appSecret.length > 0;

  return (
    <div className="space-y-3 pt-2">
      {error ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>
      ) : null}
      {testResult && (
        <div
          className={`rounded-[1rem] border px-3 py-2 text-sm ${
            testResult.valid
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border-rose-200 bg-rose-50 text-rose-700"
          }`}
        >
          {testResult.valid ? t("projectSettings.channels.validPrefix") : t("projectSettings.channels.failedPrefix")}
          {testResult.message}
        </div>
      )}
      <div className="grid gap-3 lg:grid-cols-3">
        <TextField
          label={t("projectSettings.channels.appId")}
          value={appId}
          onChange={(event) => setAppId(event.target.value)}
          placeholder={t("projectSettings.channels.appIdPlaceholder")}
          mono
        />
        <TextField
          label={t("projectSettings.channels.appSecret")}
          type="password"
          value={appSecret}
          onChange={(event) => setAppSecret(event.target.value)}
          placeholder={t("projectSettings.channels.appSecretPlaceholderEnter")}
          autoComplete="off"
          mono
        />
        <TextField
          label={t("projectSettings.channels.label")}
          value={label}
          onChange={(event) => setLabel(event.target.value)}
          placeholder={t("projectSettings.channels.labelPlaceholderDefault")}
          helperText={t("projectSettings.channels.labelHelperOptional")}
        />
      </div>
      <div className="flex flex-wrap gap-2 pt-1">
        <Button type="button" variant="secondary" size="sm" onClick={handleTest} disabled={!canSave || testing}>
          {testing ? t("projectSettings.channels.testing") : t("projectSettings.channels.test")}
        </Button>
        <Button type="button" size="sm" onClick={() => create.mutate()} disabled={!canSave || create.isPending}>
          {create.isPending ? t("projectSettings.channels.adding") : t("projectSettings.channels.addAction")}
        </Button>
        {onCancel && (
          <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
            {t("projectSettings.channels.cancel")}
          </Button>
        )}
      </div>
      <div className="space-y-1 border-t border-[var(--border-subtle)] pt-3 text-xs text-[var(--text-tertiary)]">
        <p>- {t("projectSettings.channels.secretEncrypted")}</p>
        <p>- {t("projectSettings.channels.findCredentials")}</p>
      </div>
    </div>
  );
}

function ScoutsSection({
  projectId,
  channels,
  scouts,
}: {
  projectId: string;
  channels: ChannelInfo[];
  scouts: ScoutInfo[];
}) {
  const [showForm, setShowForm] = useState(false);
  const channelLabel = new Map(channels.map((ch) => [ch.channel_id, ch.label ?? ch.feishu_app_id]));
  const { t } = useDashboardLanguage();

  return (
    <Surface id="project-scouts" className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSettings.scouts.title")}</h2>
        <span className="text-xs text-[var(--text-tertiary)]">{t("projectSettings.scouts.boundCount", { count: scouts.length })}</span>
      </div>
      <p className="text-sm text-[var(--text-secondary)]">
        {t("projectSettings.scouts.description")}
      </p>

      {scouts.length > 0 && (
        <div className="divide-y rounded-[1rem] border border-[var(--border-subtle)]">
          {scouts.map((scout) => (
            <ScoutRow
              key={scout.agent_id}
              projectId={projectId}
              scout={scout}
              channels={channels}
              channelLabel={channelLabel}
            />
          ))}
        </div>
      )}

      {channels.length === 0 ? (
        <p className="rounded-[1rem] border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-700">
          {t("projectSettings.scouts.configureChannelFirst")}
        </p>
      ) : showForm ? (
        <AddScoutForm
          projectId={projectId}
          channels={channels}
          onSuccess={() => setShowForm(false)}
          onCancel={() => setShowForm(false)}
        />
      ) : (
        <Button type="button" variant="ghost" size="sm" onClick={() => setShowForm(true)}>
          {t("projectSettings.scouts.add")}
        </Button>
      )}
    </Surface>
  );
}

function ScoutRow({
  projectId,
  scout,
  channels,
  channelLabel,
}: {
  projectId: string;
  scout: ScoutInfo;
  channels: ChannelInfo[];
  channelLabel: Map<string, string>;
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [chatId, setChatId] = useState(scout.group_id);
  const [groupName, setGroupName] = useState(scout.group_name);
  const [groupType, setGroupType] = useState<"internal" | "client">(scout.group_type);
  const [roleDescription, setRoleDescription] = useState(scout.role_description ?? "");
  const [channelId, setChannelId] = useState(scout.channel_id ?? channels[0]?.channel_id ?? "");
  const [error, setError] = useState("");
  const { t } = useDashboardLanguage();

  const update = useMutation({
    mutationFn: () => {
      const payload: UpdateScoutRequest = {};
      if (chatId.trim() !== scout.group_id) payload.chat_id = chatId.trim();
      if (groupName.trim() !== scout.group_name) payload.group_name = groupName.trim();
      if (groupType !== scout.group_type) payload.group_type = groupType;
      if (roleDescription.trim() && roleDescription.trim() !== (scout.role_description ?? "")) {
        payload.role_description = roleDescription.trim();
      }
      if (channelId !== scout.channel_id) payload.channel_id = channelId;
      return scoutsApi.update(projectId, scout.group_id, payload);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      setEditing(false);
      setError("");
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t("projectSettings.scouts.errors.updateFailed")),
  });

  const remove = useMutation({
    mutationFn: () => scoutsApi.delete(projectId, scout.group_id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["project", projectId] }),
    onError: (err) => setError(err instanceof ApiError ? err.message : t("projectSettings.scouts.errors.deleteFailed")),
  });

  const channelDisplay = scout.channel_id
    ? (channelLabel.get(scout.channel_id) ?? scout.channel_id)
    : t("projectSettings.scouts.channelFallback");

  if (editing) {
    return (
      <div className="space-y-3 bg-[var(--surface-panel-muted)] px-4 py-4">
        {error ? (
          <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>
        ) : null}
        <TextField
          label={t("projectSettings.scouts.groupChatId")}
          value={chatId}
          onChange={(event) => setChatId(event.target.value)}
          placeholder={t("projectSettings.scouts.groupChatIdPlaceholder")}
          mono
        />
        {chatId.trim() !== scout.group_id ? (
          <p className="text-xs text-amber-700">
            {t("projectSettings.scouts.routingWarning")}
          </p>
        ) : null}
        <div className="grid gap-3 lg:grid-cols-2">
          <TextField
            label={t("projectSettings.scouts.groupName")}
            value={groupName}
            onChange={(event) => setGroupName(event.target.value)}
          />
          <SelectField
            label={t("projectSettings.scouts.channelBot")}
            value={channelId}
            onChange={(event) => setChannelId(event.target.value)}
            options={channels.map((channelItem) => ({
              value: channelItem.channel_id,
              label: channelItem.label ?? channelItem.feishu_app_id,
            }))}
          />
        </div>
        <SelectField
          label={t("projectSettings.scouts.groupType")}
          value={groupType}
          onChange={(event) => setGroupType(event.target.value as "internal" | "client")}
          options={[
            { value: "internal", label: t("projectSettings.scouts.groupTypeInternal") },
            { value: "client", label: t("projectSettings.scouts.groupTypeClient") },
          ]}
        />
        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">
            {t("projectSettings.scouts.roleDescription")}
          </span>
          <textarea
            value={roleDescription}
            onChange={(event) => setRoleDescription(event.target.value)}
            rows={2}
            className={FORM_TEXTAREA_CLASS}
          />
          <span className="mt-1.5 block text-xs text-[var(--text-tertiary)]">{t("projectSettings.scouts.roleDescriptionKeep")}</span>
        </label>
        <div className="flex flex-wrap gap-2">
          <Button type="button" size="sm" onClick={() => update.mutate()} disabled={update.isPending}>
            {update.isPending ? t("projectSettings.scouts.saving") : t("projectSettings.scouts.save")}
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => {
              setEditing(false);
              setChatId(scout.group_id);
              setGroupName(scout.group_name);
              setGroupType(scout.group_type);
              setRoleDescription(scout.role_description ?? "");
              setChannelId(scout.channel_id ?? channels[0]?.channel_id ?? "");
              setError("");
            }}
          >
            {t("projectSettings.scouts.cancel")}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-3 px-4 py-3.5">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium text-[var(--text-primary)]">{scout.group_name}</span>
          <span className="font-mono text-xs text-[var(--text-tertiary)]">{scout.group_id}</span>
        </div>
        <div className="mt-0.5 flex items-center gap-3 text-xs text-[var(--text-secondary)]">
          <span>{t("projectSettings.scouts.channelPrefix", { channel: channelDisplay })}</span>
          <span>{groupType === "internal" ? t("projectSettings.scouts.groupTypeInternal") : t("projectSettings.scouts.groupTypeClient")}</span>
        </div>
      </div>
      <div className="flex shrink-0 flex-wrap gap-2">
        {error ? <span className="text-xs text-[var(--danger-primary)]">{error}</span> : null}
        <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(true)}>
          {t("projectSettings.scouts.edit")}
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => remove.mutate()}
          disabled={remove.isPending}
          className={DANGER_GHOST_BUTTON_CLASS}
        >
          {remove.isPending ? t("projectSettings.scouts.deleting") : t("projectSettings.scouts.delete")}
        </Button>
      </div>
    </div>
  );
}

function AddScoutForm({
  projectId,
  channels,
  onSuccess,
  onCancel,
}: {
  projectId: string;
  channels: ChannelInfo[];
  onSuccess: () => void;
  onCancel: () => void;
}) {
  const queryClient = useQueryClient();
  const [chatId, setChatId] = useState("");
  const [groupName, setGroupName] = useState("");
  const [groupType, setGroupType] = useState<"internal" | "client">("internal");
  const [roleDescription, setRoleDescription] = useState("");
  const [channelId, setChannelId] = useState(channels[0]?.channel_id ?? "");
  const [error, setError] = useState("");
  const { t } = useDashboardLanguage();

  const create = useMutation({
    mutationFn: () =>
      scoutsApi.create(projectId, {
        chat_id: chatId.trim(),
        group_name: groupName.trim(),
        group_type: groupType,
        role_description: roleDescription.trim(),
        channel_id: channelId,
      } satisfies CreateScoutRequest),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      onSuccess();
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t("projectSettings.scouts.errors.createFailed")),
  });

  const canSave = chatId.trim() && groupName.trim() && roleDescription.trim() && channelId;

  return (
    <div className="space-y-3 pt-2">
      <div className="rounded-[1rem] border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
        {t("projectSettings.scouts.securityModel")}
      </div>
      {error ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>
      ) : null}
      <TextField
        label={t("projectSettings.scouts.groupChatIdRequired")}
        value={chatId}
        onChange={(event) => setChatId(event.target.value)}
        placeholder={t("projectSettings.scouts.groupChatIdPlaceholder")}
        helperText={t("projectSettings.scouts.groupChatIdHelper")}
        mono
      />
      <TextField
        label={t("projectSettings.scouts.groupNameRequired")}
        value={groupName}
        onChange={(event) => setGroupName(event.target.value)}
        placeholder={t("projectSettings.scouts.groupNamePlaceholder")}
      />
      <div className="grid gap-3 lg:grid-cols-2">
        <SelectField
          label={t("projectSettings.scouts.groupType")}
          value={groupType}
          onChange={(event) => setGroupType(event.target.value as "internal" | "client")}
          options={[
            { value: "internal", label: t("projectSettings.scouts.groupTypeInternalTeam") },
            { value: "client", label: t("projectSettings.scouts.groupTypeClient") },
          ]}
        />
        <SelectField
          label={t("projectSettings.scouts.channelBot")}
          value={channelId}
          onChange={(event) => setChannelId(event.target.value)}
          options={channels.map((channelItem) => ({
            value: channelItem.channel_id,
            label: channelItem.label ?? channelItem.feishu_app_id,
          }))}
        />
      </div>
      <label className="block">
        <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">{t("projectSettings.scouts.roleDescriptionRequired")}</span>
        <textarea
          value={roleDescription}
          onChange={(event) => setRoleDescription(event.target.value)}
          rows={3}
          placeholder={t("projectSettings.scouts.roleDescriptionPlaceholder")}
          className={FORM_TEXTAREA_CLASS}
        />
      </label>
      <div className="flex flex-wrap gap-2 pt-1">
        <Button type="button" size="sm" onClick={() => create.mutate()} disabled={!canSave || create.isPending}>
          {create.isPending ? t("projectSettings.scouts.creating") : t("projectSettings.scouts.create")}
        </Button>
        <Button type="button" variant="secondary" size="sm" onClick={onCancel}>
          {t("projectSettings.scouts.cancel")}
        </Button>
      </div>
    </div>
  );
}

function summarizeProjectProfile(
  profileName: string,
  profile: { model: string; provider?: string | null },
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  if (profile.provider) {
    return t("projectSettings.ai.profileSummary.withProvider", {
      profile: profileName,
      model: profile.model,
      provider: profile.provider,
    });
  }

  return t("projectSettings.ai.profileSummary.withoutProvider", {
    profile: profileName,
    model: profile.model,
  });
}

function getProjectAiSourceLabel(
  source: EffectiveAgentAISettings["effective_source"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  return t(`projectSettings.ai.source.${source}` as const);
}
