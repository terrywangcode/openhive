"use client";

import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ExtensionActionError,
  ExtensionCatalogRow,
  ExtensionReviewBadge,
  ExtensionSection,
  ExtensionSourceBadge,
  ExtensionTrustBadge,
  ExtensionTypeBadge,
  SourceObservabilityList,
} from "@/components/extension-hub";
import { ApiError, extensionsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
import {
  buildExtensionHubEntries,
  describeExtensionSourceType,
  describeExtensionTrustTier,
  describeExtensionType,
  EXTENSION_SOURCE_OPTIONS,
  EXTENSION_TRUST_OPTIONS,
  EXTENSION_TYPE_OPTIONS,
  filterExtensionCatalog,
  summarizeExtensionGovernance,
  summarizeMarketplaceSources,
} from "@/lib/extensions-hub";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { DashboardErrorBoundary } from "@/components/ui/error-boundary";
import { PageHeader } from "@/components/ui/page-header";
import { PageLoader } from "@/components/ui/page-loader";
import { SearchField } from "@/components/ui/search-field";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { TableToolbar } from "@/components/ui/table-toolbar";
import type { ExtensionCatalogRecord } from "@/types/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardNumber } from "@/lib/dashboard-format";
import { hasActiveExtensionFilters } from "./state";

export default function ExtensionsClientPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { language, t } = useDashboardLanguage();
  const { user, isLoading } = useAuth();
  const e2eMocks = useE2eMocks();
  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : user;
  const effectiveLoading = e2eMocks ? false : isLoading;

  const [typeFilter, setTypeFilter] = useState<ExtensionCatalogRecord["extension_type"] | "">("");
  const [sourceFilter, setSourceFilter] = useState<ExtensionCatalogRecord["source_type"] | "">("");
  const [trustFilter, setTrustFilter] = useState<ExtensionCatalogRecord["trust_tier"] | "">("");
  const [searchQuery, setSearchQuery] = useState("");
  const [actionError, setActionError] = useState<ApiError | Error | null>(null);

  useEffect(() => {
    if (!effectiveLoading && !effectiveUser) {
      router.replace("/login");
    }
  }, [effectiveLoading, effectiveUser, router]);

  const canQuery = Boolean(effectiveUser);
  const isAdmin = effectiveUser?.role === "admin";
  const currentUserKey = effectiveUser?.username ?? "anonymous";

  const catalogQuery = useQuery({
    queryKey: ["extensions", "catalog", typeFilter, sourceFilter, trustFilter, searchQuery],
    queryFn: () =>
      extensionsApi.listCatalog({
        type: typeFilter || undefined,
        sourceType: sourceFilter || undefined,
        trustTier: trustFilter || undefined,
        q: searchQuery || undefined,
      }),
    enabled: canQuery && isAdmin,
  });

  const visibleCatalogQuery = useQuery({
    queryKey: ["extensions", "visible-catalog", currentUserKey],
    queryFn: () => extensionsApi.listVisibleCatalog(),
    enabled: canQuery && !isAdmin,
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

  const entries = useMemo(() => {
    if (isAdmin) {
      return buildExtensionHubEntries(catalogQuery.data?.items ?? [], installedQuery.data?.items ?? []);
    }
    const visibleCatalog = (visibleCatalogQuery.data?.items ?? []).map((item) => item.catalog);
    const filteredCatalog = filterExtensionCatalog(visibleCatalog, [], {
      type: typeFilter || undefined,
      sourceType: sourceFilter || undefined,
      trustTier: trustFilter || undefined,
      q: searchQuery || undefined,
    });
    return buildExtensionHubEntries(filteredCatalog, []);
  }, [
    catalogQuery.data?.items,
    installedQuery.data?.items,
    isAdmin,
    searchQuery,
    sourceFilter,
    trustFilter,
    typeFilter,
    visibleCatalogQuery.data?.items,
  ]);
  const visibleCatalogStatusByExtension = useMemo(
    () => new Map((visibleCatalogQuery.data?.items ?? []).map((item) => [item.catalog.extension_id, item])),
    [visibleCatalogQuery.data?.items],
  );
  const governance = useMemo(() => summarizeExtensionGovernance(entries), [entries]);
  const sourceSummary = useMemo(
    () => summarizeMarketplaceSources(sourcesQuery.data?.items ?? []),
    [sourcesQuery.data?.items],
  );

  const installMutation = useMutation({
    mutationFn: (payload: { extensionId: string; sourceId: string; version: string }) =>
      extensionsApi.install({
        extension_id: payload.extensionId,
        source_id: payload.sourceId,
        version: payload.version,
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
    mutationFn: (payload: { extensionId: string; enabled: boolean }) =>
      extensionsApi.setEnabled(payload.extensionId, {
        enabled: payload.enabled,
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

  if (effectiveLoading || !effectiveUser) {
    return (
      <PageLoader
        title={t("extensions.page.loadingTitle")}
        description={t("extensions.page.loadingDescription")}
      />
    );
  }

  const isPending = isAdmin
    ? catalogQuery.isPending || installedQuery.isPending || sourcesQuery.isPending
    : visibleCatalogQuery.isPending;
  const loadError = isAdmin
    ? catalogQuery.error ?? installedQuery.error ?? sourcesQuery.error
    : visibleCatalogQuery.error;
  const installedCount = entries.filter((entry) => entry.installed).length;
  const enabledCount = entries.filter((entry) => entry.installed?.enabled).length;
  const retryingLoad = isAdmin
    ? catalogQuery.isFetching || installedQuery.isFetching || sourcesQuery.isFetching
    : visibleCatalogQuery.isFetching;
  const hasActiveFilters = hasActiveExtensionFilters({
    typeFilter,
    sourceFilter,
    trustFilter,
    searchQuery,
  });

  const resetFilters = () => {
    setTypeFilter("");
    setSourceFilter("");
    setTrustFilter("");
    setSearchQuery("");
  };

  const retryLoad = async () => {
    if (isAdmin) {
      await Promise.all([
        catalogQuery.refetch(),
        installedQuery.refetch(),
        sourcesQuery.refetch(),
      ]);
      return;
    }
    await visibleCatalogQuery.refetch();
  };

  let stateActions: ReactNode | undefined;
  if (loadError) {
    stateActions = (
      <Button variant="secondary" onClick={() => void retryLoad()} disabled={retryingLoad}>
        {retryingLoad ? t("extensions.page.retrying") : t("extensions.page.retry")}
      </Button>
    );
  } else if (hasActiveFilters) {
    stateActions = (
      <Button variant="secondary" onClick={resetFilters}>
        {t("extensions.page.clearFilters")}
      </Button>
    );
  }

  return (
    <div data-testid="extensions-page-container" className="space-y-6">
      <PageHeader
        kicker={t("extensions.page.kicker")}
        title={t("extensions.page.title")}
        subtitle={t("extensions.page.subtitle")}
        shellContextVisible
        actionsClassName="w-full justify-between sm:w-auto sm:justify-end"
        actions={<ActionLink href="/audit" variant="subtle" className="w-full justify-center px-3 sm:w-auto">{t("extensions.page.openAuditLog")}</ActionLink>}
      />

      <DashboardErrorBoundary
        title={t("extensions.page.boundaryTitle")}
        description={t("extensions.page.boundaryDescription")}
        resetKey={`${typeFilter}:${sourceFilter}:${trustFilter}:${searchQuery}`}
      >
      <Surface tone="tint" padding="compact" className="space-y-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("extensions.page.overviewEyebrow")}
          </p>
          <h2 className="mt-1 text-base font-semibold text-[var(--text-primary)]">{t("extensions.page.overviewTitle")}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t("extensions.page.overviewDescription")}
          </p>
        </div>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <SummaryCard
            label={t("extensions.page.catalogEntries")}
            value={formatDashboardNumber(language, isAdmin ? (catalogQuery.data?.total ?? 0) : (visibleCatalogQuery.data?.total ?? 0))}
          />
          <SummaryCard label={t("extensions.page.installedHere")} value={formatDashboardNumber(language, installedCount)} tone="warning" />
          <SummaryCard label={t("extensions.page.enabledNow")} value={formatDashboardNumber(language, enabledCount)} tone="success" />
          <SummaryCard label={t("extensions.page.sourceWarnings")} value={formatDashboardNumber(language, sourceSummary.warning)} tone="danger" />
        </div>
      </Surface>

      <Surface padding="compact" className="space-y-4">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("extensions.page.filtersTitle")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("extensions.page.filtersDescription")}
              </p>
            </div>
          )}
          trailing={(
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={resetFilters}
              disabled={!hasActiveFilters}
            >
              {t("extensions.page.clearFilters")}
            </Button>
          )}
          filtersClassName="grid gap-3 md:grid-cols-2 xl:grid-cols-4"
        >
          <SelectField
            label={t("extensions.page.type")}
            controlSize="sm"
            value={typeFilter}
            onChange={(event) => setTypeFilter(event.target.value as ExtensionCatalogRecord["extension_type"] | "")}
            options={[
              { value: "", label: t("extensions.page.allTypes") },
              ...EXTENSION_TYPE_OPTIONS.map((value) => ({
                value,
                label: describeExtensionType(value, language),
              })),
            ]}
          />
          <SelectField
            label={t("extensions.page.source")}
            controlSize="sm"
            value={sourceFilter}
            onChange={(event) => setSourceFilter(event.target.value as ExtensionCatalogRecord["source_type"] | "")}
            options={[
              { value: "", label: t("extensions.page.allSources") },
              ...EXTENSION_SOURCE_OPTIONS.map((value) => ({
                value,
                label: describeExtensionSourceType(value, language),
              })),
            ]}
          />
          <SelectField
            label={t("extensions.page.trustTier")}
            controlSize="sm"
            value={trustFilter}
            onChange={(event) => setTrustFilter(event.target.value as ExtensionCatalogRecord["trust_tier"] | "")}
            options={[
              { value: "", label: t("extensions.page.allTrustTiers") },
              ...EXTENSION_TRUST_OPTIONS.map((value) => ({
                value,
                label: describeExtensionTrustTier(value, language),
              })),
            ]}
          />
          <SearchField
            label={t("extensions.page.search")}
            controlSize="sm"
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
            placeholder={t("extensions.page.searchPlaceholder")}
          />
        </TableToolbar>
      </Surface>

      <ExtensionActionError error={actionError} />

      {isPending ? (
        <PageLoader
          title={t("extensions.page.loadingCatalogTitle")}
          description={t("extensions.page.loadingCatalogDescription")}
        />
      ) : loadError ? (
        <EmptyState
          title={t("extensions.page.errorTitle")}
          description={loadError instanceof ApiError ? loadError.message : t("extensions.page.errorDescription")}
          tone="danger"
          actions={stateActions}
        />
      ) : entries.length === 0 ? (
        <EmptyState
          title={t("extensions.page.emptyTitle")}
          description={t("extensions.page.emptyDescription")}
          actions={stateActions}
        />
      ) : (
        <section className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("extensions.page.mergedCatalog")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("extensions.page.mergedCatalogDescription")}
              </p>
            </div>
            <Chip tone="neutral">
              {language === "zh-CN"
                ? `${formatDashboardNumber(language, entries.length)}${t("extensions.page.resultPlural")}`
                : `${formatDashboardNumber(language, entries.length)} ${entries.length === 1 ? t("extensions.page.resultSingular") : t("extensions.page.resultPlural")}`}
            </Chip>
          </div>

          <Surface padding="none" className="overflow-hidden">
            {entries.map((entry) => (
              <ExtensionCatalogRow
                key={entry.catalog.extension_id}
                entry={entry}
                detailHref={`/extensions/${encodeURIComponent(entry.catalog.extension_id)}`}
                installPending={
                  installMutation.isPending &&
                  installMutation.variables?.extensionId === entry.catalog.extension_id
                }
                togglePending={
                  enableMutation.isPending &&
                  enableMutation.variables?.extensionId === entry.catalog.extension_id
                }
                onInstall={() => {
                  setActionError(null);
                  installMutation.mutate({
                    extensionId: entry.catalog.extension_id,
                    sourceId: entry.catalog.source_id,
                    version: entry.catalog.version,
                  });
                }}
                onToggleEnabled={() => {
                  if (!entry.installed) return;
                  setActionError(null);
                  enableMutation.mutate({
                    extensionId: entry.catalog.extension_id,
                    enabled: !entry.installed.enabled,
                  });
                }}
                canManagePlatform={isAdmin}
                policyNote={!isAdmin
                  ? (visibleCatalogStatusByExtension.get(entry.catalog.extension_id)?.request_access_required
                      ? t("extensions.page.requestAccessHint")
                      : t("extensions.page.entitledHint"))
                  : undefined}
              />
            ))}
          </Surface>
        </section>
      )}

      <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
        {isAdmin ? (
          <ExtensionSection
            title={t("extensions.page.configuredSources")}
            description={t("extensions.page.configuredSourcesDescription")}
          >
            <SourceObservabilityList
              sources={sourcesQuery.data?.items ?? []}
              emptyText={t("extensions.page.noSources")}
            />
          </ExtensionSection>
        ) : (
          <ExtensionSection
            title={t("extensions.page.configuredSources")}
            description={t("extensions.page.configuredSourcesDescription")}
          >
            <p className="text-sm leading-6 text-[var(--text-secondary)]">
              {t("extensions.page.pmSourcesAdminOnly")}
            </p>
          </ExtensionSection>
        )}

        <ExtensionSection
          title={t("extensions.page.governanceContext")}
          description={t("extensions.page.governanceDescription")}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <SummaryCard label={t("extensions.page.reviewReady")} value={formatDashboardNumber(language, governance.reviewReady)} tone="success" compact />
            <SummaryCard label={t("extensions.page.needsReview")} value={formatDashboardNumber(language, governance.needsReview)} tone="warning" compact />
            <SummaryCard label={t("extensions.page.healthySources")} value={formatDashboardNumber(language, sourceSummary.healthy)} compact />
            <SummaryCard label={t("extensions.page.authBoundSources")} value={formatDashboardNumber(language, sourceSummary.requiresAuth)} compact />
          </div>
          <div className="flex flex-wrap gap-2">
            <ExtensionTypeBadge value="bundle" />
            <ExtensionSourceBadge value="local_upload" />
            <ExtensionTrustBadge value="verified_public" />
            <ExtensionReviewBadge value="approved" />
          </div>
          <p className="text-sm leading-6 text-[var(--text-secondary)]">
            {t("extensions.page.governanceFooter")}
          </p>
          <div>
            <ActionLink href="/audit" variant="subtle" className="w-full justify-center px-3 sm:w-auto">
              {t("extensions.page.openAuditLog")}
            </ActionLink>
          </div>
        </ExtensionSection>
      </div>
      </DashboardErrorBoundary>
    </div>
  );
}

function SummaryCard({
  label,
  value,
  tone = "neutral",
  compact = false,
}: {
  label: string;
  value: string;
  tone?: "neutral" | "success" | "warning" | "danger";
  compact?: boolean;
}) {
  const toneClass = tone === "success"
    ? "border-emerald-200 bg-emerald-50 text-emerald-900"
    : tone === "warning"
      ? "border-amber-200 bg-amber-50 text-amber-900"
      : tone === "danger"
        ? "border-rose-200 bg-rose-50 text-rose-900"
        : "border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-primary)]";

  return (
    <div className={`${compact ? "" : "min-w-[10rem]"} rounded-[1rem] border px-4 py-3 ${toneClass}`}>
      <div className="text-[11px] font-semibold uppercase tracking-[0.16em] opacity-75">{label}</div>
      <div className={`mt-2 font-semibold ${compact ? "text-lg" : "text-xl"}`}>{value}</div>
    </div>
  );
}
