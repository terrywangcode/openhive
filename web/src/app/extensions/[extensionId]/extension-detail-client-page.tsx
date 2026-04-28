"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ConsoleSectionDirectory } from "@/components/console-section-directory";
import {
  DetailFactGrid,
  ExtensionActionError,
  ExtensionReviewBadge,
  ExtensionSection,
  ExtensionSourceBadge,
  ExtensionStatusBadge,
  ExtensionTrustBadge,
  ExtensionTypeBadge,
  SourceObservabilityList,
} from "@/components/extension-hub";
import { ApiError, extensionsApi, projectsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
import {
  describeInstallStatus,
  describeExtensionRuntime,
  describeExtensionSourceType,
  describeExtensionTrustTier,
  describeReviewStatus,
  findMarketplaceSource,
  findExtensionHubEntry,
  buildExtensionHubEntries,
  formatExtensionLabel,
} from "@/lib/extensions-hub";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { PageLoader } from "@/components/ui/page-loader";
import { SelectField } from "@/components/ui/select-field";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardDateTime } from "@/lib/dashboard-format";

export default function ExtensionDetailClientPage() {
  const params = useParams<{ extensionId: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { language, t } = useDashboardLanguage();
  const { user, isLoading } = useAuth();
  const e2eMocks = useE2eMocks();
  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : user;
  const effectiveLoading = e2eMocks ? false : isLoading;
  const extensionId = decodeURIComponent(params.extensionId);

  const [actionError, setActionError] = useState<ApiError | Error | null>(null);
  const [assignmentType, setAssignmentType] = useState<"project" | "agent">("project");
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [selectedAgentId, setSelectedAgentId] = useState("");
  const [assignmentMessage, setAssignmentMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!effectiveLoading && !effectiveUser) {
      router.replace("/login");
    }
  }, [effectiveLoading, effectiveUser, router]);

  const canQuery = Boolean(effectiveUser);
  const isAdmin = effectiveUser?.role === "admin";
  const catalogQuery = useQuery({
    queryKey: ["extensions", "catalog", "detail", extensionId],
    queryFn: () => extensionsApi.listCatalog(),
    enabled: canQuery && isAdmin,
  });
  const visibleCatalogQuery = useQuery({
    queryKey: ["extensions", "visible-catalog", "detail", extensionId],
    queryFn: () => extensionsApi.listVisibleCatalog(),
    enabled: canQuery && !isAdmin,
  });
  const installedQuery = useQuery({
    queryKey: ["extensions", "installed"],
    queryFn: () => extensionsApi.listInstalled(),
    enabled: canQuery && isAdmin,
  });
  const sourcesQuery = useQuery({
    queryKey: ["extensions", "sources"],
    queryFn: () => extensionsApi.listSources(),
    enabled: canQuery && isAdmin,
  });
  const projectsQuery = useQuery({
    queryKey: ["projects", "extension-assignments"],
    queryFn: () => projectsApi.list(),
    enabled: canQuery,
  });
  const fallbackProjectId = projectsQuery.data?.[0]?.project_id ?? "";
  const resolvedSelectedProjectId = selectedProjectId || fallbackProjectId;
  const selectedProjectQuery = useQuery({
    queryKey: ["projects", resolvedSelectedProjectId, "extension-assignment-detail"],
    queryFn: () => projectsApi.get(resolvedSelectedProjectId),
    enabled: canQuery && Boolean(resolvedSelectedProjectId),
  });
  const fallbackAgentId = selectedProjectQuery.data?.scouts[0]?.agent_id ?? "";
  const resolvedSelectedAgentId = assignmentType === "agent" ? (selectedAgentId || fallbackAgentId) : "";

  const entry = useMemo(() => {
    if (isAdmin) {
      return findExtensionHubEntry(catalogQuery.data?.items ?? [], installedQuery.data?.items ?? [], extensionId);
    }
    const visibleCatalog = (visibleCatalogQuery.data?.items ?? []).map((item) => item.catalog);
    return buildExtensionHubEntries(visibleCatalog, []).find((item) => item.catalog.extension_id === extensionId) ?? null;
  }, [catalogQuery.data?.items, extensionId, installedQuery.data?.items, isAdmin, visibleCatalogQuery.data?.items]);
  const visibleCatalogItem = useMemo(
    () => (visibleCatalogQuery.data?.items ?? []).find((item) => item.catalog.extension_id === extensionId) ?? null,
    [extensionId, visibleCatalogQuery.data?.items],
  );
  const sourceRecord = useMemo(
    () => findMarketplaceSource(sourcesQuery.data?.items ?? [], entry?.catalog.source_id ?? ""),
    [entry?.catalog.source_id, sourcesQuery.data?.items],
  );
  const supportsDirectAssignment = entry?.catalog.extension_type === "skill_pack" || entry?.catalog.extension_type === "bundle";
  const isAssignmentTargetReady = Boolean(resolvedSelectedProjectId) && (
    assignmentType === "project" || Boolean(resolvedSelectedAgentId)
  );
  const selectedTargetAssignments = useMemo(() => {
    if (!selectedProjectQuery.data) {
      return [];
    }
    if (assignmentType === "project") {
      return selectedProjectQuery.data.keeper_skill_assignments ?? [];
    }
    return selectedProjectQuery.data.scouts.find((scout) => scout.agent_id === resolvedSelectedAgentId)?.installed_skill_assignments ?? [];
  }, [assignmentType, resolvedSelectedAgentId, selectedProjectQuery.data]);
  const selectedTargetExtensionAssignments = useMemo(() => {
    if (!selectedProjectQuery.data) {
      return [];
    }
    if (assignmentType === "project") {
      return selectedProjectQuery.data.keeper_extension_assignments ?? [];
    }
    return selectedProjectQuery.data.scouts.find((scout) => scout.agent_id === resolvedSelectedAgentId)?.extension_assignments ?? [];
  }, [assignmentType, resolvedSelectedAgentId, selectedProjectQuery.data]);
  const hasCurrentAssignmentForTarget = selectedTargetExtensionAssignments.some((assignment) => (
    assignment.extension_id === extensionId && assignment.assignment_type === assignmentType
  ));
  const directoryItems = [
    { id: "extension-overview", title: t("extensions.detail.overviewTitle"), description: t("extensions.detail.overviewDescription") },
    { id: "extension-source", title: t("extensions.detail.sourceTitle"), description: t("extensions.detail.sourceDescription") },
    { id: "extension-trust-review", title: t("extensions.detail.trustReviewTitle"), description: t("extensions.detail.trustReviewDescription") },
    { id: "extension-governance-context", title: t("extensions.detail.governanceContextTitle"), description: t("extensions.detail.governanceContextDescription") },
    { id: "extension-capabilities", title: t("extensions.detail.capabilitiesTitle"), description: t("extensions.detail.capabilitiesDescription") },
    { id: "extension-install-state", title: t("extensions.detail.installStateTitle"), description: t("extensions.detail.installStateDescription") },
    { id: "extension-assignment", title: t("extensions.detail.assignmentTitle"), description: t("extensions.detail.assignmentDescription") },
  ];

  const installMutation = useMutation({
    mutationFn: () => extensionsApi.install({
      extension_id: extensionId,
      source_id: entry?.catalog.source_id ?? "",
      version: entry?.catalog.version ?? "",
    }),
    onSuccess: async () => {
      setActionError(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["extensions", "catalog"] }),
        queryClient.invalidateQueries({ queryKey: ["extensions", "installed"] }),
      ]);
    },
    onError: (error) => {
      setActionError(error instanceof Error ? error : new Error(t("extensions.page.installError")));
    },
  });

  const enableMutation = useMutation({
    mutationFn: () => extensionsApi.setEnabled(extensionId, {
      enabled: !(entry?.installed?.enabled ?? false),
    }),
    onSuccess: async () => {
      setActionError(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["extensions", "catalog"] }),
        queryClient.invalidateQueries({ queryKey: ["extensions", "installed"] }),
      ]);
    },
    onError: (error) => {
      setActionError(error instanceof Error ? error : new Error(t("extensions.page.updateError")));
    },
  });

  const assignMutation = useMutation({
    mutationFn: () => extensionsApi.assign({
      project_id: resolvedSelectedProjectId,
      extension_id: extensionId,
      version: entry?.catalog.version ?? "",
      assignment_type: assignmentType,
      ...(assignmentType === "agent" ? { agent_id: resolvedSelectedAgentId } : {}),
    }),
    onSuccess: async () => {
      setActionError(null);
      setAssignmentMessage(
        assignmentType === "agent"
          ? t("extensions.detail.assignmentSuccessAgent")
          : t("extensions.detail.assignmentSuccessProject"),
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["extensions", "catalog"] }),
        queryClient.invalidateQueries({ queryKey: ["extensions", "installed"] }),
        queryClient.invalidateQueries({ queryKey: ["projects"] }),
        queryClient.invalidateQueries({ queryKey: ["projects", resolvedSelectedProjectId] }),
      ]);
    },
    onError: (error) => {
      setAssignmentMessage(null);
      setActionError(error instanceof Error ? error : new Error(t("extensions.page.updateError")));
    },
  });

  const unassignMutation = useMutation({
    mutationFn: () => extensionsApi.unassign({
      project_id: resolvedSelectedProjectId,
      extension_id: extensionId,
      assignment_type: assignmentType,
      ...(assignmentType === "agent" ? { agent_id: resolvedSelectedAgentId } : {}),
    }),
    onSuccess: async () => {
      setActionError(null);
      setAssignmentMessage(
        assignmentType === "agent"
          ? t("extensions.detail.unassignmentSuccessAgent")
          : t("extensions.detail.unassignmentSuccessProject"),
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["extensions", "catalog"] }),
        queryClient.invalidateQueries({ queryKey: ["extensions", "installed"] }),
        queryClient.invalidateQueries({ queryKey: ["projects"] }),
        queryClient.invalidateQueries({ queryKey: ["projects", resolvedSelectedProjectId] }),
      ]);
    },
    onError: (error) => {
      setAssignmentMessage(null);
      setActionError(error instanceof Error ? error : new Error(t("extensions.page.updateError")));
    },
  });

  if (effectiveLoading || !effectiveUser) {
    return <PageLoader title={t("extensions.page.loadingTitle")} description={t("extensions.page.loadingDescription")} />;
  }

  const detailPending = isAdmin
    ? catalogQuery.isPending || installedQuery.isPending || sourcesQuery.isPending
    : visibleCatalogQuery.isPending;
  if (detailPending) {
    return (
      <div className="space-y-4">
        <ActionLink href="/extensions">{t("extensions.detail.backToHub")}</ActionLink>
        <PageLoader title={t("extensions.page.loadingTitle")} description={t("extensions.page.loadingDescription")} />
      </div>
    );
  }

  const loadError = isAdmin
    ? catalogQuery.error ?? installedQuery.error ?? sourcesQuery.error
    : visibleCatalogQuery.error;
  if (loadError || !entry) {
    return (
      <div className="space-y-4">
        <ActionLink href="/extensions">{t("extensions.detail.backToHub")}</ActionLink>
        <EmptyState
          title={t("extensions.detail.notFoundTitle")}
          description={loadError instanceof Error
            ? loadError.message
            : t("extensions.detail.notFoundDescription", { extensionId })}
          tone="danger"
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        kicker={t("extensions.page.kicker")}
        title={entry.catalog.display_name}
        subtitle={entry.catalog.description}
        shellContextVisible
        actions={(
          <>
            <ActionLink href="/extensions" variant="subtle" className="px-3">
              {t("extensions.detail.backToHubShort")}
            </ActionLink>
            {entry.catalog.docs_url ? (
              <ActionLink href={entry.catalog.docs_url} variant="subtle" className="px-3">
                {t("extensions.detail.openDocs")}
              </ActionLink>
            ) : null}
          </>
        )}
      />

      <div className="space-y-4 rounded-[1.25rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-tint)] p-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-3">
            <div className="flex flex-wrap gap-2">
              <ExtensionTypeBadge value={entry.catalog.extension_type} />
              <ExtensionSourceBadge value={entry.catalog.source_type} />
              <ExtensionTrustBadge value={entry.catalog.trust_tier} />
              <ExtensionReviewBadge value={entry.catalog.review_status} />
            </div>
            <p className="break-all font-mono text-xs text-[var(--text-secondary)]">{entry.catalog.extension_id}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <ExtensionStatusBadge entry={entry} />
            {!isAdmin ? null : !entry.installed ? (
              <Button
                size="sm"
                onClick={() => {
                  setActionError(null);
                  installMutation.mutate();
                }}
                disabled={installMutation.isPending}
              >
                {installMutation.isPending ? t("extensions.card.installing") : t("extensions.card.install")}
              </Button>
            ) : (
              <Button
                size="sm"
                variant={entry.installed.enabled ? "warning" : "success"}
                onClick={() => {
                  setActionError(null);
                  enableMutation.mutate();
                }}
                disabled={enableMutation.isPending}
              >
                {enableMutation.isPending
                  ? t("extensions.card.saving")
                  : (entry.installed.enabled ? t("extensions.card.disable") : t("extensions.card.enable"))}
              </Button>
            )}
          </div>
        </div>
      </div>

      <ConsoleSectionDirectory
        title={t("extensions.detail.directoryTitle")}
        description={t("extensions.detail.directoryDescription")}
        items={directoryItems}
      />

      <ExtensionActionError error={(actionError ?? (loadError as Error | null))} />

      <ExtensionSection
        id="extension-overview"
        title={t("extensions.detail.overviewTitle")}
        description={t("extensions.detail.overviewDescription")}
      >
        <DetailFactGrid
          facts={[
            { label: t("extensions.detail.version"), value: entry.catalog.version, mono: true },
            { label: t("extensions.detail.publisher"), value: entry.catalog.publisher },
            { label: t("extensions.detail.runtime"), value: describeExtensionRuntime(entry.catalog.runtime, language) },
            {
              label: t("extensions.detail.installedState"),
              value: entry.installed ? describeInstallStatus(entry, language) : t("extensions.detail.notInstalled"),
            },
          ]}
        />
      </ExtensionSection>

      <div className="grid gap-6 xl:grid-cols-2">
        <ExtensionSection
          id="extension-source"
          title={t("extensions.detail.sourceTitle")}
          description={t("extensions.detail.sourceDescription")}
        >
          <DetailFactGrid
            facts={[
              { label: t("extensions.detail.sourceType"), value: describeExtensionSourceType(entry.catalog.source_type, language) },
              { label: t("extensions.detail.sourceId"), value: entry.catalog.source_id, mono: true },
              { label: t("extensions.detail.installRef"), value: entry.catalog.install_ref ?? t("extensions.detail.notPublished"), mono: true },
              { label: t("extensions.detail.docsUrl"), value: entry.catalog.docs_url ?? t("extensions.detail.noDocsLink"), mono: true },
            ]}
          />
        </ExtensionSection>

        <ExtensionSection
          id="extension-trust-review"
          title={t("extensions.detail.trustReviewTitle")}
          description={t("extensions.detail.trustReviewDescription")}
        >
          <DetailFactGrid
            facts={[
              { label: t("extensions.detail.trustTier"), value: describeExtensionTrustTier(entry.catalog.trust_tier, language) },
              { label: t("extensions.detail.reviewStatus"), value: describeReviewStatus(entry.catalog.review_status, language) },
              {
                label: t("extensions.detail.operationalStance"),
                value: entry.catalog.trust_tier === "first_party"
                  ? t("extensions.detail.firstPartyRollout")
                  : t("extensions.detail.reviewBeforeActivation"),
              },
              {
                label: t("extensions.detail.installGuidance"),
                value: entry.installed?.enabled
                  ? t("extensions.detail.alreadyActive")
                  : t("extensions.detail.installThenEnable"),
              },
            ]}
          />
        </ExtensionSection>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <ExtensionSection
          id="extension-source-observability"
          title={t("extensions.detail.sourceObservabilityTitle")}
          description={t("extensions.detail.sourceObservabilityDescription")}
        >
          <SourceObservabilityList
            sources={sourceRecord ? [sourceRecord] : []}
            emptyText={t("extensions.detail.noSourceObservability")}
          />
        </ExtensionSection>

        <ExtensionSection
          id="extension-governance-context"
          title={t("extensions.detail.governanceContextTitle")}
          description={t("extensions.detail.governanceContextDescription")}
        >
          <DetailFactGrid
            facts={[
              { label: t("extensions.detail.reviewStatus"), value: describeReviewStatus(entry.catalog.review_status, language) },
              { label: t("extensions.detail.requiredCapabilities"), value: String((entry.catalog.capabilities_required ?? []).length) },
              { label: t("extensions.detail.publishedChannels"), value: String((entry.catalog.supported_channel_providers ?? []).length) },
              { label: t("extensions.detail.auditNextStep"), value: t("extensions.detail.auditNextStepValue") },
            ]}
          />
          <div className="mt-4">
            <ActionLink href="/audit" variant="subtle" className="px-3">
              {t("extensions.page.openAuditLog")}
            </ActionLink>
          </div>
        </ExtensionSection>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <ExtensionSection
          id="extension-capabilities"
          title={t("extensions.detail.capabilitiesTitle")}
          description={t("extensions.detail.capabilitiesDescription")}
        >
          <CapabilityList
            title={t("extensions.detail.provides")}
            items={entry.catalog.capabilities_provided ?? []}
            emptyText={t("extensions.detail.noProvidedCapabilities")}
          />
          <CapabilityList
            title={t("extensions.detail.requires")}
            items={entry.catalog.capabilities_required ?? []}
            emptyText={t("extensions.detail.noRequiredCapabilities")}
          />
        </ExtensionSection>

        <ExtensionSection
          id="extension-channels"
          title={t("extensions.detail.channelsTitle")}
          description={t("extensions.detail.channelsDescription")}
        >
          {(entry.catalog.supported_channel_providers ?? []).length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {(entry.catalog.supported_channel_providers ?? []).map((provider) => (
                <Chip key={provider} tone="neutral">
                  {formatExtensionLabel(provider)}
                </Chip>
              ))}
            </div>
          ) : (
            <p className="text-sm text-[var(--text-secondary)]">{t("extensions.detail.noChannelConstraints")}</p>
          )}
        </ExtensionSection>
      </div>

      <ExtensionSection
        id="extension-install-state"
        title={t("extensions.detail.installStateTitle")}
        description={t("extensions.detail.installStateDescription")}
      >
        <DetailFactGrid
          facts={[
            {
              label: t("extensions.detail.installState"),
              value: entry.installed ? describeInstallStatus(entry, language) : t("extensions.detail.notInstalled"),
              mono: Boolean(entry.installed),
            },
            {
              label: t("extensions.detail.enabled"),
              value: entry.installed ? String(entry.installed.enabled) : "false",
            },
            {
              label: t("extensions.detail.installedAt"),
              value: entry.installed?.installed_at
                ? formatDashboardDateTime(language, entry.installed.installed_at)
                : t("extensions.detail.notInstalled"),
              mono: Boolean(entry.installed),
            },
            {
              label: t("extensions.detail.installedBy"),
              value: entry.installed?.installed_by ?? t("extensions.detail.notInstalled"),
              mono: Boolean(entry.installed),
            },
          ]}
        />
      </ExtensionSection>

      <ExtensionSection
        id="extension-assignment"
        title={t("extensions.detail.assignmentTitle")}
        description={t("extensions.detail.assignmentDescription")}
      >
        {!isAdmin ? (
          <EmptyState
            title={visibleCatalogItem?.request_access_required
              ? t("extensions.detail.requestAccessTitle")
              : t("extensions.detail.assignmentUnavailableTitle")}
            description={visibleCatalogItem?.request_access_required
              ? t("extensions.detail.requestAccessDescription")
              : t("extensions.detail.pmAssignmentDescription")}
          />
        ) : !supportsDirectAssignment ? (
          <p className="text-sm text-[var(--text-secondary)]">
            {t("extensions.detail.assignmentUnavailable")}
          </p>
        ) : entry.installed?.enabled ? (
          <div className="space-y-4">
            <div className="grid gap-3 md:grid-cols-2">
              <SelectField
                label={t("extensions.detail.selectProject")}
                controlSize="sm"
                value={resolvedSelectedProjectId}
                onChange={(event) => {
                  setAssignmentMessage(null);
                  setSelectedProjectId(event.target.value);
                  setSelectedAgentId("");
                }}
                options={[
                  { value: "", label: t("extensions.detail.selectProjectPlaceholder") },
                  ...(projectsQuery.data ?? []).map((project) => ({
                    value: project.project_id,
                    label: project.project_name,
                  })),
                ]}
              />
              <SelectField
                label={t("extensions.detail.selectTarget")}
                controlSize="sm"
                value={assignmentType}
                onChange={(event) => {
                  setAssignmentMessage(null);
                  setAssignmentType(event.target.value as "project" | "agent");
                }}
                options={[
                  { value: "project", label: t("extensions.detail.targetProject") },
                  { value: "agent", label: t("extensions.detail.targetScout") },
                ]}
              />
            </div>

            {assignmentType === "agent" ? (
              <SelectField
                label={t("extensions.detail.selectScout")}
                controlSize="sm"
                value={resolvedSelectedAgentId}
                onChange={(event) => {
                  setAssignmentMessage(null);
                  setSelectedAgentId(event.target.value);
                }}
                options={[
                  { value: "", label: t("extensions.detail.selectScoutPlaceholder") },
                  ...((selectedProjectQuery.data?.scouts ?? []).map((scout) => ({
                    value: scout.agent_id,
                    label: `${scout.group_name} (${scout.group_id})`,
                  }))),
                ]}
              />
            ) : (
              <p className="text-sm text-[var(--text-secondary)]">
                {t("extensions.detail.projectAssignmentHint")}
              </p>
            )}

            {assignmentMessage ? (
              <div className="rounded-[1rem] border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
                {assignmentMessage}
              </div>
            ) : null}

            <div className="flex flex-wrap items-center gap-3">
              {hasCurrentAssignmentForTarget ? (
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    setActionError(null);
                    setAssignmentMessage(null);
                    unassignMutation.mutate();
                  }}
                  disabled={
                    unassignMutation.isPending ||
                    selectedProjectQuery.isPending ||
                    !isAssignmentTargetReady
                  }
                >
                  {unassignMutation.isPending ? t("extensions.detail.unassigning") : t("extensions.detail.unassign")}
                </Button>
              ) : (
                <Button
                  type="button"
                  size="sm"
                  onClick={() => {
                    setActionError(null);
                    setAssignmentMessage(null);
                    assignMutation.mutate();
                  }}
                  disabled={
                    assignMutation.isPending ||
                    selectedProjectQuery.isPending ||
                    !isAssignmentTargetReady
                  }
                >
                  {assignMutation.isPending ? t("extensions.detail.assigning") : t("extensions.detail.assign")}
                </Button>
              )}
              <p className="text-sm text-[var(--text-secondary)]">
                {assignmentType === "agent"
                  ? t("extensions.detail.agentAssignmentHint")
                  : t("extensions.detail.projectAssignmentHint")}
              </p>
            </div>

            <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                {t("extensions.detail.currentSkillsTitle")}
              </h3>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {assignmentType === "agent"
                  ? t("extensions.detail.currentSkillsDescriptionAgent")
                  : t("extensions.detail.currentSkillsDescriptionProject")}
              </p>
              {selectedTargetAssignments.length > 0 ? (
                <div className="mt-3 flex flex-wrap gap-2">
                  {selectedTargetAssignments.map((assignment) => (
                    <Chip key={`${assignment.name}:${assignment.version ?? "unknown"}`} tone="neutral">
                      {assignment.name}
                    </Chip>
                  ))}
                </div>
              ) : (
                <p className="mt-3 text-sm text-[var(--text-secondary)]">
                  {t("extensions.detail.noCurrentSkills")}
                </p>
              )}
            </div>
          </div>
        ) : (
          <p className="text-sm text-[var(--text-secondary)]">{t("extensions.detail.assignmentBlocked")}</p>
        )}
      </ExtensionSection>
    </div>
  );
}

function CapabilityList({
  title,
  items,
  emptyText,
}: {
  title: string;
  items: string[];
  emptyText: string;
}) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
      <h3 className="text-sm font-semibold text-[var(--text-primary)]">{title}</h3>
      {items.length > 0 ? (
        <ul className="mt-3 space-y-2">
          {items.map((item) => (
            <li
              key={item}
              className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2 font-mono text-xs text-[var(--text-primary)]"
            >
              {item}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-sm text-[var(--text-secondary)]">{emptyText}</p>
      )}
    </div>
  );
}
