"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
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
import { ApiError, extensionsApi } from "@/lib/api";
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
  formatExtensionLabel,
} from "@/lib/extensions-hub";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { PageLoader } from "@/components/ui/page-loader";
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

  useEffect(() => {
    if (!effectiveLoading && !effectiveUser) {
      router.replace("/login");
    }
  }, [effectiveLoading, effectiveUser, router]);

  const canQuery = Boolean(effectiveUser);
  const catalogQuery = useQuery({
    queryKey: ["extensions", "catalog", "detail", extensionId],
    queryFn: () => extensionsApi.listCatalog(),
    enabled: canQuery,
  });
  const installedQuery = useQuery({
    queryKey: ["extensions", "installed"],
    queryFn: () => extensionsApi.listInstalled(),
    enabled: canQuery,
  });
  const sourcesQuery = useQuery({
    queryKey: ["extensions", "sources"],
    queryFn: () => extensionsApi.listSources(),
    enabled: canQuery,
  });

  const entry = useMemo(
    () => findExtensionHubEntry(catalogQuery.data?.items ?? [], installedQuery.data?.items ?? [], extensionId),
    [catalogQuery.data?.items, installedQuery.data?.items, extensionId],
  );
  const sourceRecord = useMemo(
    () => findMarketplaceSource(sourcesQuery.data?.items ?? [], entry?.catalog.source_id ?? ""),
    [entry?.catalog.source_id, sourcesQuery.data?.items],
  );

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

  if (effectiveLoading || !effectiveUser) {
    return <PageLoader title={t("extensions.page.loadingTitle")} description={t("extensions.page.loadingDescription")} />;
  }

  if (catalogQuery.isPending || installedQuery.isPending || sourcesQuery.isPending) {
    return (
      <div className="space-y-4">
        <ActionLink href="/extensions">{t("extensions.detail.backToHub")}</ActionLink>
        <PageLoader title={t("extensions.page.loadingTitle")} description={t("extensions.page.loadingDescription")} />
      </div>
    );
  }

  const loadError = catalogQuery.error ?? installedQuery.error ?? sourcesQuery.error;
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
            {!entry.installed ? (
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
                onClick={() => {
                  setActionError(null);
                  enableMutation.mutate();
                }}
                disabled={enableMutation.isPending}
                className={`${
                  entry.installed.enabled
                    ? "border-amber-300 bg-amber-50 text-amber-900 hover:border-amber-300 hover:bg-amber-100 hover:text-amber-900"
                    : "border-emerald-700 bg-emerald-700 text-white hover:border-emerald-800 hover:bg-emerald-800"
                }`}
              >
                {enableMutation.isPending
                  ? t("extensions.card.saving")
                  : (entry.installed.enabled ? t("extensions.card.disable") : t("extensions.card.enable"))}
              </Button>
            )}
          </div>
        </div>
      </div>

      <ExtensionActionError error={(actionError ?? (loadError as Error | null))} />

      <ExtensionSection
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
          title={t("extensions.detail.sourceObservabilityTitle")}
          description={t("extensions.detail.sourceObservabilityDescription")}
        >
          <SourceObservabilityList
            sources={sourceRecord ? [sourceRecord] : []}
            emptyText={t("extensions.detail.noSourceObservability")}
          />
        </ExtensionSection>

        <ExtensionSection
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
