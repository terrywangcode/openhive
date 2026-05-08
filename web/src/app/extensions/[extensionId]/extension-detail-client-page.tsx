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
import { adminApi, ApiError, extensionsApi, projectsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
import {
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
import type {
  AuthorizedUser,
  ProjectDetail,
  PlatformExtensionEntitlementRecord,
  PlatformExtensionEntitlementRights,
} from "@/types/api";

type RightsKey = keyof Required<PlatformExtensionEntitlementRights>;
type RightsDraft = Record<RightsKey, boolean>;
type RightsDraftState = {
  key: string;
  rights: RightsDraft;
};

type PmAssignmentTarget = {
  value: string;
  assignmentType: "project" | "agent";
  agentId: string | null;
  label: string;
  subtitle: string;
};

const RIGHT_KEYS = [
  "can_assign",
  "can_edit_local_copy",
  "can_pin_version",
  "can_upgrade_version",
  "can_override_source",
  "can_promote_shared",
] as const satisfies readonly RightsKey[];

const DEFAULT_RIGHTS: RightsDraft = {
  can_assign: true,
  can_edit_local_copy: true,
  can_pin_version: true,
  can_upgrade_version: true,
  can_override_source: false,
  can_promote_shared: false,
};

const CHECKBOX_CLASS =
  "mt-0.5 h-4 w-4 rounded border border-[var(--border-strong)] bg-[var(--surface-panel)] text-[var(--text-primary)]";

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
  const [selectedOperatorId, setSelectedOperatorId] = useState("");
  const [rightsDraftState, setRightsDraftState] = useState<RightsDraftState>({
    key: "",
    rights: DEFAULT_RIGHTS,
  });
  const [grantMessage, setGrantMessage] = useState<string | null>(null);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [selectedTargetValue, setSelectedTargetValue] = useState("");
  const [pmAssignmentMessage, setPmAssignmentMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!effectiveLoading && !effectiveUser) {
      router.replace("/login");
    }
  }, [effectiveLoading, effectiveUser, router]);

  const canQuery = Boolean(effectiveUser);
  const isAdmin = effectiveUser?.role === "admin";
  const currentUserKey = effectiveUser?.username ?? "anonymous";
  const catalogQuery = useQuery({
    queryKey: ["extensions", "catalog", "detail", extensionId],
    queryFn: () => extensionsApi.listCatalog(),
    enabled: canQuery && isAdmin,
  });
  const visibleCatalogQuery = useQuery({
    queryKey: ["extensions", "visible-catalog", "detail", extensionId, currentUserKey],
    queryFn: () => extensionsApi.listVisibleCatalog(),
    enabled: canQuery && !isAdmin,
    staleTime: 0,
  });
  const projectsQuery = useQuery({
    queryKey: ["projects", "extension-detail", currentUserKey],
    queryFn: () => projectsApi.list(),
    enabled: canQuery && !isAdmin,
    staleTime: 0,
  });
  const fallbackProjectId = projectsQuery.data?.[0]?.project_id ?? "";
  const resolvedSelectedProjectId = selectedProjectId || fallbackProjectId;
  const selectedProjectQuery = useQuery({
    queryKey: ["projects", resolvedSelectedProjectId, "extension-detail", currentUserKey],
    queryFn: () => projectsApi.get(resolvedSelectedProjectId),
    enabled: canQuery && !isAdmin && Boolean(resolvedSelectedProjectId),
    staleTime: 0,
  });
  const projectUsableQuery = useQuery({
    queryKey: ["project-usable-extensions", resolvedSelectedProjectId, currentUserKey],
    queryFn: () => extensionsApi.listProjectUsable(resolvedSelectedProjectId),
    enabled: canQuery && !isAdmin && Boolean(resolvedSelectedProjectId),
    staleTime: 0,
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
  const usersQuery = useQuery({
    queryKey: ["admin", "users", "extension-detail", extensionId],
    queryFn: () => adminApi.listUsers(),
    enabled: canQuery && isAdmin,
  });
  const entitlementsQuery = useQuery({
    queryKey: ["platform-extension-entitlements", extensionId],
    queryFn: () => extensionsApi.listEntitlements({ extensionId }),
    enabled: canQuery && isAdmin,
  });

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
  const pmAssignmentTargets = useMemo(
    () => buildPmAssignmentTargets(selectedProjectQuery.data, t),
    [selectedProjectQuery.data, t],
  );
  const resolvedTargetValue = pmAssignmentTargets.some((target) => target.value === selectedTargetValue)
    ? selectedTargetValue
    : (pmAssignmentTargets[0]?.value ?? "");
  const selectedAssignmentTarget = pmAssignmentTargets.find((target) => target.value === resolvedTargetValue) ?? null;
  const pmUsableExtension = useMemo(
    () => (projectUsableQuery.data?.items ?? []).find((item) => item.catalog.extension_id === extensionId) ?? null,
    [extensionId, projectUsableQuery.data?.items],
  );
  const pmTargetAssignment = useMemo(
    () => (pmUsableExtension?.assignments ?? []).find((assignment) => (
      selectedAssignmentTarget?.assignmentType === "project"
        ? assignment.assignment_type === "project"
        : assignment.assignment_type === "agent" && assignment.agent_id === selectedAssignmentTarget?.agentId
    )) ?? null,
    [pmUsableExtension?.assignments, selectedAssignmentTarget],
  );
  const pmRights = normalizeRights(visibleCatalogItem?.entitlement?.rights ?? pmUsableExtension?.entitlement.rights);
  const pmCanAssign = pmRights.can_assign;
  const pmInstallReady = Boolean(pmUsableExtension?.installed?.enabled);
  const visibleInstalledRecord = isAdmin ? (entry?.installed ?? null) : (pmUsableExtension?.installed ?? null);
  const pmAssignmentLoading = projectsQuery.isPending || (
    Boolean(resolvedSelectedProjectId) && (selectedProjectQuery.isPending || projectUsableQuery.isPending)
  );
  const pmTargetReady = Boolean(resolvedSelectedProjectId && selectedAssignmentTarget && pmUsableExtension);
  const sourceRecord = useMemo(
    () => findMarketplaceSource(sourcesQuery.data?.items ?? [], entry?.catalog.source_id ?? ""),
    [entry?.catalog.source_id, sourcesQuery.data?.items],
  );
  const pmUsers = useMemo(
    () => buildPmUserOptions(usersQuery.data ?? []),
    [usersQuery.data],
  );
  const entitlements = useMemo(
    () => [...(entitlementsQuery.data?.items ?? [])].sort(sortEntitlements),
    [entitlementsQuery.data?.items],
  );
  const effectiveSelectedOperatorId = selectedOperatorId || pmUsers[0]?.username || "";
  const selectedEntitlement = entitlements.find((entitlement) => (
    entitlement.operator_user_id === effectiveSelectedOperatorId
  )) ?? null;
  const grantDraftIsUnsaved = !selectedEntitlement && Boolean(effectiveSelectedOperatorId);
  const draftKey = `${extensionId}:${effectiveSelectedOperatorId}`;
  const rightsDraft = rightsDraftState.key === draftKey
    ? rightsDraftState.rights
    : normalizeRights(selectedEntitlement?.rights);
  const grantIsDirty = selectedEntitlement
    ? !rightsEqual(rightsDraft, normalizeRights(selectedEntitlement.rights))
    : true;
  const directoryItems = [
    { id: "extension-overview", title: t("extensions.detail.overviewTitle"), description: t("extensions.detail.overviewDescription") },
    { id: "extension-source", title: t("extensions.detail.sourceTitle"), description: t("extensions.detail.sourceDescription") },
    { id: "extension-trust-review", title: t("extensions.detail.trustReviewTitle"), description: t("extensions.detail.trustReviewDescription") },
    { id: "extension-governance-context", title: t("extensions.detail.governanceContextTitle"), description: t("extensions.detail.governanceContextDescription") },
    { id: "extension-capabilities", title: t("extensions.detail.capabilitiesTitle"), description: t("extensions.detail.capabilitiesDescription") },
    { id: "extension-install-state", title: t("extensions.detail.installStateTitle"), description: t("extensions.detail.installStateDescription") },
    {
      id: "extension-assignment",
      title: isAdmin ? t("extensions.detail.assignmentTitle") : t("extensions.detail.pmInstallTitle"),
      description: isAdmin ? t("extensions.detail.assignmentDescription") : t("extensions.detail.pmInstallDescription"),
    },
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

  const grantMutation = useMutation({
    mutationFn: () => extensionsApi.updateEntitlement(extensionId, effectiveSelectedOperatorId, {
      rights: rightsDraft,
    }),
    onSuccess: async () => {
      setActionError(null);
      setGrantMessage(selectedEntitlement
        ? t("projectSettings.extensionGrants.notice.updated")
        : t("projectSettings.extensionGrants.notice.created"));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["platform-extension-entitlements", extensionId] }),
        queryClient.invalidateQueries({ queryKey: ["platform-extension-entitlements"] }),
        queryClient.invalidateQueries({ queryKey: ["extensions", "visible-catalog"] }),
      ]);
    },
    onError: (error) => {
      setGrantMessage(null);
      setActionError(error instanceof Error ? error : new Error(t("extensions.page.updateError")));
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (entitlement: PlatformExtensionEntitlementRecord) =>
      extensionsApi.deleteEntitlement(entitlement.extension_id, entitlement.operator_user_id),
    onSuccess: async () => {
      setActionError(null);
      setGrantMessage(t("projectSettings.extensionGrants.notice.revoked"));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["platform-extension-entitlements", extensionId] }),
        queryClient.invalidateQueries({ queryKey: ["platform-extension-entitlements"] }),
        queryClient.invalidateQueries({ queryKey: ["extensions", "visible-catalog"] }),
      ]);
    },
    onError: (error) => {
      setGrantMessage(null);
      setActionError(error instanceof Error ? error : new Error(t("extensions.page.updateError")));
    },
  });

  const pmAssignMutation = useMutation({
    mutationFn: () => {
      if (!pmUsableExtension || !selectedAssignmentTarget || !resolvedSelectedProjectId) {
        throw new Error(t("extensions.detail.pmInstallUnavailableDescription"));
      }
      return extensionsApi.assign({
        project_id: resolvedSelectedProjectId,
        extension_id: extensionId,
        version: pmUsableExtension.installed?.version ?? entry?.catalog.version ?? "",
        assignment_type: selectedAssignmentTarget.assignmentType,
        ...(selectedAssignmentTarget.assignmentType === "agent" && selectedAssignmentTarget.agentId
          ? { agent_id: selectedAssignmentTarget.agentId }
          : {}),
      });
    },
    onSuccess: async () => {
      setActionError(null);
      setPmAssignmentMessage(t("projectSettings.extensions.notice.assignSuccess"));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["project", resolvedSelectedProjectId] }),
        queryClient.invalidateQueries({ queryKey: ["projects", resolvedSelectedProjectId] }),
        queryClient.invalidateQueries({ queryKey: ["project-usable-extensions", resolvedSelectedProjectId] }),
      ]);
    },
    onError: (error) => {
      setPmAssignmentMessage(null);
      setActionError(error instanceof Error ? error : new Error(t("extensions.page.updateError")));
    },
  });

  const pmUnassignMutation = useMutation({
    mutationFn: () => {
      if (!pmUsableExtension || !selectedAssignmentTarget || !resolvedSelectedProjectId) {
        throw new Error(t("extensions.detail.pmInstallUnavailableDescription"));
      }
      return extensionsApi.unassign({
        project_id: resolvedSelectedProjectId,
        extension_id: extensionId,
        assignment_type: selectedAssignmentTarget.assignmentType,
        ...(selectedAssignmentTarget.assignmentType === "agent" && selectedAssignmentTarget.agentId
          ? { agent_id: selectedAssignmentTarget.agentId }
          : {}),
      });
    },
    onSuccess: async () => {
      setActionError(null);
      setPmAssignmentMessage(t("projectSettings.extensions.notice.unassignSuccess"));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["project", resolvedSelectedProjectId] }),
        queryClient.invalidateQueries({ queryKey: ["projects", resolvedSelectedProjectId] }),
        queryClient.invalidateQueries({ queryKey: ["project-usable-extensions", resolvedSelectedProjectId] }),
      ]);
    },
    onError: (error) => {
      setPmAssignmentMessage(null);
      setActionError(error instanceof Error ? error : new Error(t("extensions.page.updateError")));
    },
  });
  const pmAssignmentBusy = pmAssignMutation.isPending || pmUnassignMutation.isPending;

  if (effectiveLoading || !effectiveUser) {
    return <PageLoader title={t("extensions.page.loadingTitle")} description={t("extensions.page.loadingDescription")} />;
  }

  const detailPending = isAdmin
    ? catalogQuery.isPending || installedQuery.isPending || sourcesQuery.isPending || usersQuery.isPending || entitlementsQuery.isPending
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
    ? catalogQuery.error ?? installedQuery.error ?? sourcesQuery.error ?? usersQuery.error ?? entitlementsQuery.error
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
              value: visibleInstalledRecord
                ? (visibleInstalledRecord.enabled
                  ? t("extensions.enum.install.enabled")
                  : t("extensions.enum.install.disabled"))
                : t("extensions.detail.notInstalled"),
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
              value: visibleInstalledRecord
                ? (visibleInstalledRecord.enabled
                  ? t("extensions.enum.install.enabled")
                  : t("extensions.enum.install.disabled"))
                : t("extensions.detail.notInstalled"),
              mono: Boolean(visibleInstalledRecord),
            },
            {
              label: t("extensions.detail.enabled"),
              value: visibleInstalledRecord ? String(visibleInstalledRecord.enabled) : "false",
            },
            {
              label: t("extensions.detail.installedAt"),
              value: visibleInstalledRecord?.installed_at
                ? formatDashboardDateTime(language, visibleInstalledRecord.installed_at)
                : t("extensions.detail.notInstalled"),
              mono: Boolean(visibleInstalledRecord),
            },
            {
              label: t("extensions.detail.installedBy"),
              value: visibleInstalledRecord?.installed_by ?? t("extensions.detail.notInstalled"),
              mono: Boolean(visibleInstalledRecord),
            },
          ]}
        />
      </ExtensionSection>

      <ExtensionSection
        id="extension-assignment"
        title={isAdmin ? t("extensions.detail.assignmentTitle") : t("extensions.detail.pmInstallTitle")}
        description={isAdmin ? t("extensions.detail.assignmentDescription") : t("extensions.detail.pmInstallDescription")}
      >
        {!isAdmin && visibleCatalogItem?.request_access_required ? (
          <EmptyState
            title={t("extensions.detail.requestAccessTitle")}
            description={t("extensions.detail.requestAccessDescription")}
          />
        ) : !isAdmin ? (
          <div className="space-y-4">
            {pmAssignmentMessage ? (
              <div className="rounded-[1rem] border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
                {pmAssignmentMessage}
              </div>
            ) : null}

            {pmAssignmentLoading ? (
              <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3 text-sm text-[var(--text-secondary)]">
                {t("projectSettings.extensions.loading")}
              </div>
            ) : (projectsQuery.data ?? []).length === 0 ? (
              <EmptyState
                title={t("extensions.detail.pmInstallNoProjectsTitle")}
                description={t("extensions.detail.pmInstallNoProjectsDescription")}
              />
            ) : !pmUsableExtension ? (
              <EmptyState
                title={t("extensions.detail.pmInstallUnavailableTitle")}
                description={t("extensions.detail.pmInstallUnavailableDescription")}
              />
            ) : (
              <>
                <div className="grid gap-3 md:grid-cols-2">
                  <SelectField
                    label={t("extensions.detail.selectProject")}
                    controlSize="sm"
                    value={resolvedSelectedProjectId}
                    onChange={(event) => {
                      setSelectedProjectId(event.target.value);
                      setSelectedTargetValue("");
                      setPmAssignmentMessage(null);
                    }}
                    options={(projectsQuery.data ?? []).map((project) => ({
                      value: project.project_id,
                      label: project.project_name,
                    }))}
                  />
                  <SelectField
                    label={t("projectSettings.extensions.targetAgent")}
                    controlSize="sm"
                    value={resolvedTargetValue}
                    onChange={(event) => {
                      setSelectedTargetValue(event.target.value);
                      setPmAssignmentMessage(null);
                    }}
                    options={pmAssignmentTargets.map((target) => ({
                      value: target.value,
                      label: target.label,
                    }))}
                    helperText={pmAssignmentTargets.length === 0 ? t("projectSettings.extensions.noTargets") : undefined}
                  />
                </div>

                <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3 text-sm text-[var(--text-secondary)]">
                  <div className="flex flex-wrap items-center gap-2">
                    <Chip tone={pmTargetAssignment ? "success" : "neutral"}>
                      {pmTargetAssignment
                        ? t("projectSettings.extensions.assigned")
                        : t("projectSettings.extensions.notAssigned")}
                    </Chip>
                    <Chip tone={pmInstallReady ? "success" : "warning"}>
                      {pmInstallReady
                        ? t("projectSettings.extensionGrants.installState.enabled")
                        : pmUsableExtension.installed
                          ? t("projectSettings.extensionGrants.installState.disabled")
                          : t("projectSettings.extensionGrants.installState.notInstalled")}
                    </Chip>
                    <Chip tone={pmCanAssign ? "success" : "warning"}>
                      {pmCanAssign
                        ? t("extensions.detail.pmCanAssign")
                        : t("extensions.detail.pmCannotAssign")}
                    </Chip>
                  </div>
                  <p className="mt-2 text-xs leading-5 text-[var(--text-tertiary)]">
                    {selectedAssignmentTarget?.subtitle ?? t("projectSettings.extensions.noTargets")}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  {pmTargetAssignment ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      disabled={!pmTargetReady || !pmCanAssign || pmAssignmentBusy}
                      onClick={() => {
                        setActionError(null);
                        setPmAssignmentMessage(null);
                        pmUnassignMutation.mutate();
                      }}
                    >
                      {pmUnassignMutation.isPending
                        ? t("extensions.detail.unassigning")
                        : t("projectSettings.extensions.unassign")}
                    </Button>
                  ) : (
                    <Button
                      type="button"
                      size="sm"
                      disabled={!pmTargetReady || !pmInstallReady || !pmCanAssign || pmAssignmentBusy}
                      onClick={() => {
                        setActionError(null);
                        setPmAssignmentMessage(null);
                        pmAssignMutation.mutate();
                      }}
                    >
                      {pmAssignMutation.isPending
                        ? t("extensions.detail.assigning")
                        : t("projectSettings.extensions.assign")}
                    </Button>
                  )}
                  <ActionLink href={`/projects/${encodeURIComponent(resolvedSelectedProjectId)}/settings`} variant="subtle" className="px-3">
                    {t("extensions.detail.pmInstallOpenProjectSettings")}
                  </ActionLink>
                </div>

                {!pmInstallReady ? (
                  <p className="text-xs leading-5 text-[var(--text-tertiary)]">
                    {t("projectSettings.extensions.installBlocked")}
                  </p>
                ) : null}
                {!pmCanAssign ? (
                  <p className="text-xs leading-5 text-[var(--text-tertiary)]">
                    {t("projectSettings.extensions.assignBlocked")}
                  </p>
                ) : null}
              </>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            {grantMessage ? (
              <div className="rounded-[1rem] border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
                {grantMessage}
              </div>
            ) : null}

            {pmUsers.length === 0 ? (
              <EmptyState
                title={t("extensions.detail.noPmUsersTitle")}
                description={t("extensions.detail.noPmUsersDescription")}
              />
            ) : (
              <>
                <div className="grid gap-3 md:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
                  <SelectField
                    label={t("projectSettings.extensionGrants.operator")}
                    controlSize="sm"
                    value={effectiveSelectedOperatorId}
                    onChange={(event) => {
                      setSelectedOperatorId(event.target.value);
                      setGrantMessage(null);
                    }}
                    options={pmUsers.map((pmUser) => ({
                      value: pmUser.username,
                      label: formatPmUserLabel(pmUser),
                    }))}
                    helperText={t("projectSettings.extensionGrants.operator.helper")}
                  />
                  <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3 text-sm text-[var(--text-secondary)]">
                    <div className="flex flex-wrap items-center gap-2">
                      <Chip tone={entry.installed?.enabled ? "success" : "warning"}>
                        {entry.installed?.enabled
                          ? t("projectSettings.extensionGrants.installState.enabled")
                          : entry.installed
                            ? t("projectSettings.extensionGrants.installState.disabled")
                            : t("projectSettings.extensionGrants.installState.notInstalled")}
                      </Chip>
                      <Chip tone={selectedEntitlement ? "success" : "neutral"}>
                        {selectedEntitlement
                          ? t("extensions.detail.pmEntitled")
                          : t("extensions.detail.pmNotEntitled")}
                      </Chip>
                    </div>
                    <p className="mt-2 text-xs leading-5 text-[var(--text-tertiary)]">
                      {t("extensions.detail.pmGrantScope", { operator: effectiveSelectedOperatorId })}
                    </p>
                  </div>
                </div>

                <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                      {t("projectSettings.extensionGrants.rightsTitle")}
                    </h3>
                    {grantDraftIsUnsaved ? (
                      <Chip tone="warning">{t("projectSettings.extensionGrants.draftBadge")}</Chip>
                    ) : null}
                  </div>
                  <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                    {t("projectSettings.extensionGrants.rightsDescription")}
                  </p>
                  {grantDraftIsUnsaved ? (
                    <div className="mt-3 rounded-[0.85rem] border border-amber-200 bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-900">
                      {t("projectSettings.extensionGrants.draftNotice", {
                        action: t("projectSettings.extensionGrants.grant"),
                      })}
                    </div>
                  ) : null}
                  <div className="mt-4 grid gap-3 sm:grid-cols-2">
                    {RIGHT_KEYS.map((key) => (
                      <label
                        key={key}
                        className="flex items-start gap-3 rounded-[0.85rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3"
                      >
                        <input
                          type="checkbox"
                          className={CHECKBOX_CLASS}
                          checked={rightsDraft[key]}
                          onChange={(event) => {
                            setRightsDraftState({
                              key: draftKey,
                              rights: { ...rightsDraft, [key]: event.target.checked },
                            });
                            setGrantMessage(null);
                          }}
                        />
                        <span>
                          <span className="block text-sm font-medium text-[var(--text-primary)]">
                            {t(`projectSettings.extensionGrants.right.${key}` as const)}
                          </span>
                          <span className="mt-1 block text-xs leading-5 text-[var(--text-secondary)]">
                            {t(`projectSettings.extensionGrants.right.${key}.helper` as const)}
                          </span>
                        </span>
                      </label>
                    ))}
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-xs leading-5 text-[var(--text-tertiary)]">
                    {t("projectSettings.extensionGrants.scope.pm", { operator: effectiveSelectedOperatorId })}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {selectedEntitlement ? (
                      <Button
                        type="button"
                        variant="danger"
                        size="sm"
                        disabled={revokeMutation.isPending}
                        onClick={() => {
                          setActionError(null);
                          setGrantMessage(null);
                          revokeMutation.mutate(selectedEntitlement);
                        }}
                      >
                        {t("projectSettings.extensionGrants.revoke")}
                      </Button>
                    ) : null}
                    <Button
                      type="button"
                      size="sm"
                      variant={grantIsDirty ? "primary" : "secondary"}
                      disabled={!effectiveSelectedOperatorId || grantMutation.isPending || !grantIsDirty}
                      onClick={() => {
                        setActionError(null);
                        setGrantMessage(null);
                        grantMutation.mutate();
                      }}
                    >
                      {grantMutation.isPending
                        ? t("projectSettings.extensionGrants.saving")
                        : selectedEntitlement
                          ? t("projectSettings.extensionGrants.update")
                          : t("projectSettings.extensionGrants.grant")}
                    </Button>
                  </div>
                </div>

                <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
                  <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                    {t("projectSettings.extensionGrants.currentTitle")}
                  </h3>
                  <p className="mt-1 text-sm text-[var(--text-secondary)]">
                    {t("extensions.detail.currentPmGrantsDescription")}
                  </p>
                  {entitlements.length === 0 ? (
                    <p className="mt-3 text-sm text-[var(--text-secondary)]">
                      {t("projectSettings.extensionGrants.emptyDescription")}
                    </p>
                  ) : (
                    <div className="mt-4 grid gap-3">
                      {entitlements.map((entitlement) => {
                        const rights = normalizeRights(entitlement.rights);
                        return (
                          <div
                            key={`${entitlement.extension_id}:${entitlement.operator_user_id}`}
                            className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-3">
                              <div>
                                <h4 className="text-sm font-semibold text-[var(--text-primary)]">
                                  {t("projectSettings.extensionGrants.card.pmScope", { operator: entitlement.operator_user_id })}
                                </h4>
                                <p className="mt-1 text-xs leading-5 text-[var(--text-tertiary)]">
                                  {t("projectSettings.extensionGrants.card.updated", {
                                    by: entitlement.updated_by,
                                    at: formatDashboardDateTime(language, entitlement.updated_at),
                                  })}
                                </p>
                              </div>
                              <div className="flex flex-wrap gap-2">
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="secondary"
                                  onClick={() => {
                                    setSelectedOperatorId(entitlement.operator_user_id);
                                    setGrantMessage(null);
                                  }}
                                >
                                  {t("projectSettings.extensionGrants.edit")}
                                </Button>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="danger"
                                  disabled={revokeMutation.isPending}
                                  onClick={() => {
                                    setActionError(null);
                                    setGrantMessage(null);
                                    revokeMutation.mutate(entitlement);
                                  }}
                                >
                                  {t("projectSettings.extensionGrants.revoke")}
                                </Button>
                              </div>
                            </div>
                            <div className="mt-3 flex flex-wrap gap-2">
                              {RIGHT_KEYS.map((key) => (
                                <Chip key={key} tone={rights[key] ? rightTone(key) : "neutral"}>
                                  {t(`projectSettings.extensionGrants.right.${key}` as const)}
                                </Chip>
                              ))}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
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

function buildPmUserOptions(users: AuthorizedUser[]): AuthorizedUser[] {
  return users
    .filter((user) => user.role === "pm")
    .sort((left, right) => left.username.localeCompare(right.username));
}

function formatPmUserLabel(user: AuthorizedUser): string {
  return user.name && user.name !== user.username
    ? `${user.name} (${user.username})`
    : user.username;
}

function buildPmAssignmentTargets(
  project: ProjectDetail | undefined,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): PmAssignmentTarget[] {
  if (!project) {
    return [];
  }
  const keeperAgentId = project.agents.find((agent) => agent.agent_type === "keeper")?.agent_id
    ?? `keeper:${project.project_id}`;
  return [
    {
      value: "project",
      assignmentType: "project",
      agentId: null,
      label: `${t("projectSettings.extensions.target.keeper")} (${keeperAgentId})`,
      subtitle: t("projectSettings.extensions.target.keeperDescription"),
    },
    ...project.scouts.map((scout) => ({
      value: `agent:${scout.agent_id}`,
      assignmentType: "agent" as const,
      agentId: scout.agent_id,
      label: `${scout.group_name} (${scout.group_id})`,
      subtitle: t("projectSettings.extensions.target.scoutDescription", { groupId: scout.group_id ?? "" }),
    })),
  ];
}

function normalizeRights(rights: PlatformExtensionEntitlementRights | undefined): RightsDraft {
  return {
    can_assign: rights?.can_assign ?? DEFAULT_RIGHTS.can_assign,
    can_edit_local_copy: rights?.can_edit_local_copy ?? DEFAULT_RIGHTS.can_edit_local_copy,
    can_pin_version: rights?.can_pin_version ?? DEFAULT_RIGHTS.can_pin_version,
    can_upgrade_version: rights?.can_upgrade_version ?? DEFAULT_RIGHTS.can_upgrade_version,
    can_override_source: rights?.can_override_source ?? DEFAULT_RIGHTS.can_override_source,
    can_promote_shared: rights?.can_promote_shared ?? DEFAULT_RIGHTS.can_promote_shared,
  };
}

function rightsEqual(left: RightsDraft, right: RightsDraft): boolean {
  return RIGHT_KEYS.every((key) => left[key] === right[key]);
}

function sortEntitlements(
  left: PlatformExtensionEntitlementRecord,
  right: PlatformExtensionEntitlementRecord,
): number {
  return left.operator_user_id.localeCompare(right.operator_user_id)
    || left.extension_id.localeCompare(right.extension_id);
}

function rightTone(key: RightsKey): "success" | "neutral" | "warning" {
  if (key === "can_assign" || key === "can_edit_local_copy") {
    return "success";
  }
  if (key === "can_override_source" || key === "can_promote_shared") {
    return "warning";
  }
  return "neutral";
}
