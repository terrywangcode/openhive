"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ExtensionActionError,
  ExtensionCatalogCard,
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
  EXTENSION_SOURCE_OPTIONS,
  EXTENSION_TRUST_OPTIONS,
  EXTENSION_TYPE_OPTIONS,
  formatExtensionLabel,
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

export default function ExtensionsClientPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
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

  const catalogQuery = useQuery({
    queryKey: ["extensions", "catalog", typeFilter, sourceFilter, trustFilter, searchQuery],
    queryFn: () =>
      extensionsApi.listCatalog({
        type: typeFilter || undefined,
        sourceType: sourceFilter || undefined,
        trustTier: trustFilter || undefined,
        q: searchQuery || undefined,
      }),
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

  const entries = useMemo(
    () => buildExtensionHubEntries(catalogQuery.data?.items ?? [], installedQuery.data?.items ?? []),
    [catalogQuery.data?.items, installedQuery.data?.items],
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
      setActionError(error instanceof Error ? error : new Error("Failed to install extension."));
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
      setActionError(error instanceof Error ? error : new Error("Failed to update extension state."));
    },
  });

  if (effectiveLoading || !effectiveUser) {
    return (
      <PageLoader
        title="Loading Extension Hub"
        description="Preparing the extension catalog, installed state, and source health."
      />
    );
  }

  const isPending = catalogQuery.isPending || installedQuery.isPending || sourcesQuery.isPending;
  const loadError = catalogQuery.error ?? installedQuery.error ?? sourcesQuery.error;
  const installedCount = entries.filter((entry) => entry.installed).length;
  const enabledCount = entries.filter((entry) => entry.installed?.enabled).length;

  return (
    <div data-testid="extensions-page-container" className="space-y-6">
      <PageHeader
        kicker="Extensions"
        title="Extension Hub"
        subtitle="Browse built-in and imported extensions, compare governance signals, and manage instance availability from one dashboard surface."
        actions={<ActionLink href="/audit" variant="subtle" className="px-3">Open audit log</ActionLink>}
      />

      <DashboardErrorBoundary
        title="Extension Hub unavailable"
        description="A catalog widget failed while rendering. Try again to recover the dashboard view."
        resetKey={`${typeFilter}:${sourceFilter}:${trustFilter}:${searchQuery}`}
      >
      <Surface tone="tint" padding="compact" className="space-y-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            Catalog overview
          </p>
          <h2 className="mt-1 text-base font-semibold text-[var(--text-primary)]">Instance extension posture</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Installed state, enabled coverage, and source health stay visible without switching to a separate governance page.
          </p>
        </div>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <SummaryCard label="Catalog entries" value={String(catalogQuery.data?.total ?? 0)} />
          <SummaryCard label="Installed here" value={String(installedCount)} tone="warning" />
          <SummaryCard label="Enabled now" value={String(enabledCount)} tone="success" />
          <SummaryCard label="Source warnings" value={String(sourceSummary.warning)} tone="danger" />
        </div>
      </Surface>

      <Surface padding="compact" className="space-y-4">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Filters</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Slice the merged catalog by type, source, trust tier, or a direct search query.
              </p>
            </div>
          )}
          trailing={(
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => {
                setTypeFilter("");
                setSourceFilter("");
                setTrustFilter("");
                setSearchQuery("");
              }}
            >
              Clear filters
            </Button>
          )}
          filtersClassName="grid gap-3 md:grid-cols-2 xl:grid-cols-4"
        >
          <SelectField
            label="Type"
            controlSize="sm"
            value={typeFilter}
            onChange={(event) => setTypeFilter(event.target.value as ExtensionCatalogRecord["extension_type"] | "")}
            options={[
              { value: "", label: "All types" },
              ...EXTENSION_TYPE_OPTIONS.map((value) => ({
                value,
                label: formatExtensionLabel(value),
              })),
            ]}
          />
          <SelectField
            label="Source"
            controlSize="sm"
            value={sourceFilter}
            onChange={(event) => setSourceFilter(event.target.value as ExtensionCatalogRecord["source_type"] | "")}
            options={[
              { value: "", label: "All sources" },
              ...EXTENSION_SOURCE_OPTIONS.map((value) => ({
                value,
                label: formatExtensionLabel(value),
              })),
            ]}
          />
          <SelectField
            label="Trust tier"
            controlSize="sm"
            value={trustFilter}
            onChange={(event) => setTrustFilter(event.target.value as ExtensionCatalogRecord["trust_tier"] | "")}
            options={[
              { value: "", label: "All trust tiers" },
              ...EXTENSION_TRUST_OPTIONS.map((value) => ({
                value,
                label: formatExtensionLabel(value),
              })),
            ]}
          />
          <SearchField
            label="Search"
            controlSize="sm"
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
            placeholder="Name, publisher, source..."
          />
        </TableToolbar>
      </Surface>

      <ExtensionActionError error={actionError} />

      {isPending ? (
        <PageLoader
          title="Loading extension catalog"
          description="Merging catalog entries, installed packages, and source status for this instance."
        />
      ) : loadError ? (
        <EmptyState
          title="Failed to load Extension Hub"
          description={loadError instanceof ApiError ? loadError.message : "The extension catalog is temporarily unavailable."}
          tone="danger"
        />
      ) : entries.length === 0 ? (
        <EmptyState
          title="No extensions match these filters"
          description="Try a wider source or trust view to compare built-in and imported packages together."
        />
      ) : (
        <section className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Merged catalog</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Installed extensions stay pinned to the top so operators can see what is already
                active in this instance.
              </p>
            </div>
            <Chip tone="neutral">{entries.length} result{entries.length !== 1 ? "s" : ""}</Chip>
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            {entries.map((entry) => (
              <ExtensionCatalogCard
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
              />
            ))}
          </div>
        </section>
      )}

      <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
        <ExtensionSection
          title="Configured sources"
          description="Source health stays next to catalog browsing so operators can see which feeds are current and which need follow-up."
        >
          <SourceObservabilityList
            sources={sourcesQuery.data?.items ?? []}
            emptyText="No marketplace sources are configured for this instance yet."
          />
        </ExtensionSection>

        <ExtensionSection
          title="Governance context"
          description="Trust, review, and install posture stay visible so rollout decisions can happen without leaving the hub."
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <SummaryCard label="Review-ready" value={String(governance.reviewReady)} tone="success" compact />
            <SummaryCard label="Needs review" value={String(governance.needsReview)} tone="warning" compact />
            <SummaryCard label="Healthy sources" value={String(sourceSummary.healthy)} compact />
            <SummaryCard label="Auth-bound sources" value={String(sourceSummary.requiresAuth)} compact />
          </div>
          <div className="flex flex-wrap gap-2">
            <ExtensionTypeBadge value="bundle" />
            <ExtensionSourceBadge value="local_upload" />
            <ExtensionTrustBadge value="verified_public" />
            <ExtensionReviewBadge value="approved" />
          </div>
          <p className="text-sm leading-6 text-[var(--text-secondary)]">
            Install and enable actions stay paired with trust tier, review status, and source
            visibility so the hub can double as an operator governance surface instead of only a
            package list.
          </p>
          <div>
            <ActionLink href="/audit" variant="subtle" className="px-3">
              Open audit log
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
