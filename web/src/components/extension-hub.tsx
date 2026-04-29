"use client";

import type { ReactNode } from "react";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import type { ApiError } from "@/lib/api";
import {
  describeExtensionType,
  describeExtensionRuntime,
  describeExtensionSourceType,
  describeExtensionTrustTier,
  describeMarketplaceSourceSyncStatus,
  describeReviewStatus,
  describeInstallStatus,
  type ExtensionHubEntry,
} from "@/lib/extensions-hub";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import type { ExtensionCatalogRecord, MarketplaceSourceRecord, MarketplaceSourceType } from "@/types/api";

type ExtensionActionButtonsProps = {
  entry: ExtensionHubEntry;
  detailHref: string;
  installPending: boolean;
  togglePending: boolean;
  onInstall: () => void;
  onToggleEnabled: () => void;
  canManagePlatform?: boolean;
  policyNote?: ReactNode;
};

export function ExtensionCatalogCard({
  entry,
  detailHref,
  installPending,
  togglePending,
  onInstall,
  onToggleEnabled,
  canManagePlatform = true,
  policyNote,
}: ExtensionActionButtonsProps) {
  const { language, t } = useDashboardLanguage();
  const requiredCapabilityCount = (entry.catalog.capabilities_required ?? []).length;

  return (
    <Surface
      as="article"
      padding="compact"
      className="space-y-4 transition-shadow hover:shadow-[var(--dashboard-shadow-raised)]"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <ExtensionTypeBadge value={entry.catalog.extension_type} />
            <ExtensionSourceBadge value={entry.catalog.source_type} />
            <ExtensionTrustBadge value={entry.catalog.trust_tier} />
            <ExtensionReviewBadge value={entry.catalog.review_status} />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">{entry.catalog.display_name}</h2>
            <p className="mt-1 break-all font-mono text-xs text-[var(--text-secondary)]">
              {entry.catalog.extension_id}
            </p>
          </div>
        </div>
        <ExtensionStatusBadge entry={entry} />
      </div>

      <p className="text-sm leading-6 text-[var(--text-secondary)]">{entry.catalog.description}</p>

      {policyNote ? (
        <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3 text-sm leading-6 text-[var(--text-secondary)]">
          {policyNote}
        </div>
      ) : null}

      <dl className="grid gap-3 sm:grid-cols-2">
        <CompactFact label={t("extensions.card.version")} value={entry.catalog.version} mono />
        <CompactFact label={t("extensions.card.publisher")} value={entry.catalog.publisher} />
        <CompactFact
          label={t("extensions.card.channels")}
          value={(entry.catalog.supported_channel_providers ?? []).length > 0
            ? (entry.catalog.supported_channel_providers ?? []).join(", ")
            : t("extensions.card.noChannelConstraints")}
        />
        <CompactFact label={t("extensions.card.runtime")} value={describeExtensionRuntime(entry.catalog.runtime, language)} />
      </dl>

      <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
              {t("extensions.card.governanceContext")}
            </div>
            <div className="mt-2 text-sm text-[var(--text-secondary)]">
              {t("extensions.card.reviewStatus")}:{" "}
              <span className="font-medium text-[var(--text-primary)]">
                {describeReviewStatus(entry.catalog.review_status, language)}
              </span>
            </div>
          </div>
          <div className="text-sm text-[var(--text-secondary)]">
            {language === "zh-CN"
              ? `${requiredCapabilityCount}${requiredCapabilityCount === 1
                ? t("extensions.card.requiredCapabilitySingular")
                : t("extensions.card.requiredCapabilityPlural")}`
              : `${requiredCapabilityCount} ${requiredCapabilityCount === 1
                ? t("extensions.card.requiredCapabilitySingular")
                : t("extensions.card.requiredCapabilityPlural")}`}
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <ActionLink href={detailHref} variant="subtle" className="px-3">
          {t("extensions.card.viewDetails")}
        </ActionLink>
        {!canManagePlatform ? null : !entry.installed ? (
          <Button type="button" size="sm" onClick={onInstall} disabled={installPending}>
            {installPending ? t("extensions.card.installing") : t("extensions.card.install")}
          </Button>
        ) : (
          <Button
            type="button"
            variant={entry.installed.enabled ? "warning" : "success"}
            onClick={onToggleEnabled}
            disabled={togglePending}
            size="sm"
          >
            {togglePending
              ? t("extensions.card.saving")
              : (entry.installed.enabled ? t("extensions.card.disable") : t("extensions.card.enable"))}
          </Button>
        )}
      </div>
    </Surface>
  );
}

export function ExtensionCatalogRow({
  entry,
  detailHref,
  installPending,
  togglePending,
  onInstall,
  onToggleEnabled,
  canManagePlatform = true,
  policyNote,
}: ExtensionActionButtonsProps) {
  const { language, t } = useDashboardLanguage();
  const channelText = (entry.catalog.supported_channel_providers ?? []).length > 0
    ? (entry.catalog.supported_channel_providers ?? []).join(", ")
    : t("extensions.card.noChannelConstraints");
  const requiredCapabilityCount = (entry.catalog.capabilities_required ?? []).length;

  return (
    <article className="grid gap-4 border-b border-[var(--border-subtle)] px-4 py-4 last:border-b-0 lg:grid-cols-[minmax(0,2fr)_minmax(8rem,0.8fr)_minmax(9rem,0.9fr)_auto] lg:items-center">
      <div className="min-w-0 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <ExtensionTypeBadge value={entry.catalog.extension_type} />
          <ExtensionStatusBadge entry={entry} />
        </div>
        <div>
          <h3 className="text-base font-semibold text-[var(--text-primary)]">{entry.catalog.display_name}</h3>
          <p className="mt-1 break-all font-mono text-xs text-[var(--text-secondary)]">
            {entry.catalog.extension_id}
          </p>
        </div>
        <p className="line-clamp-2 text-sm leading-6 text-[var(--text-secondary)]">
          {policyNote ?? entry.catalog.description}
        </p>
      </div>

      <div className="grid gap-2 text-sm text-[var(--text-secondary)]">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
            {t("extensions.card.publisher")}
          </div>
          <div className="mt-1 font-medium text-[var(--text-primary)] [overflow-wrap:anywhere]">
            {entry.catalog.publisher}
          </div>
        </div>
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
            {t("extensions.card.version")}
          </div>
          <div className="mt-1 font-mono text-xs text-[var(--text-primary)]">{entry.catalog.version}</div>
        </div>
      </div>

      <div className="space-y-2">
        <div className="flex flex-wrap gap-2">
          <ExtensionSourceBadge value={entry.catalog.source_type} />
          <ExtensionTrustBadge value={entry.catalog.trust_tier} />
          <ExtensionReviewBadge value={entry.catalog.review_status} />
        </div>
        <p className="text-xs leading-5 text-[var(--text-secondary)]">
          {describeExtensionRuntime(entry.catalog.runtime, language)} · {channelText} ·{" "}
          {language === "zh-CN"
            ? `${requiredCapabilityCount}${requiredCapabilityCount === 1
              ? t("extensions.card.requiredCapabilitySingular")
              : t("extensions.card.requiredCapabilityPlural")}`
            : `${requiredCapabilityCount} ${requiredCapabilityCount === 1
              ? t("extensions.card.requiredCapabilitySingular")
              : t("extensions.card.requiredCapabilityPlural")}`}
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2 lg:justify-end">
        <ActionLink href={detailHref} variant="subtle" className="px-3">
          {t("extensions.card.viewDetails")}
        </ActionLink>
        {!canManagePlatform ? null : !entry.installed ? (
          <Button type="button" size="sm" onClick={onInstall} disabled={installPending}>
            {installPending ? t("extensions.card.installing") : t("extensions.card.install")}
          </Button>
        ) : (
          <Button
            type="button"
            variant={entry.installed.enabled ? "warning" : "success"}
            onClick={onToggleEnabled}
            disabled={togglePending}
            size="sm"
          >
            {togglePending
              ? t("extensions.card.saving")
              : (entry.installed.enabled ? t("extensions.card.disable") : t("extensions.card.enable"))}
          </Button>
        )}
      </div>
    </article>
  );
}

export function ExtensionActionError({ error }: { error: ApiError | Error | null }) {
  if (!error) {
    return null;
  }

  return (
    <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
      {error.message}
    </div>
  );
}

export function ExtensionStatusBadge({ entry }: { entry: ExtensionHubEntry }) {
  const { language } = useDashboardLanguage();
  const tone = !entry.installed ? "neutral" : entry.installed.enabled ? "success" : "warning";
  return <StatusBadge label={describeInstallStatus(entry, language)} tone={tone} showDot={false} />;
}

export function ExtensionTypeBadge({ value }: { value: string }) {
  const { language } = useDashboardLanguage();
  return (
    <Chip tone="info" className="uppercase tracking-[0.14em]">
      {describeExtensionType(value as ExtensionCatalogRecord["extension_type"], language)}
    </Chip>
  );
}

export function ExtensionSourceBadge({ value }: { value: string }) {
  const { language } = useDashboardLanguage();
  return (
    <Chip tone="neutral" className="uppercase tracking-[0.14em]">
      {describeExtensionSourceType(value as MarketplaceSourceType, language)}
    </Chip>
  );
}

export function ExtensionTrustBadge({ value }: { value: string }) {
  const { language } = useDashboardLanguage();
  const tone = value === "first_party"
    ? "success"
    : value === "verified_public" || value === "private_signed"
      ? "warning"
      : "danger";
  return (
    <Chip tone={tone} className="uppercase tracking-[0.14em]">
      {describeExtensionTrustTier(value as ExtensionCatalogRecord["trust_tier"], language)}
    </Chip>
  );
}

export function ExtensionReviewBadge({ value }: { value: string }) {
  const { language } = useDashboardLanguage();
  const tone = value === "first_party"
    ? "success"
    : value === "approved" || value === "verified"
      ? "info"
      : "warning";
  return <Chip tone={tone} className="uppercase tracking-[0.14em]">{describeReviewStatus(value, language)}</Chip>;
}

export function SourceSyncBadge({ source }: { source: MarketplaceSourceRecord }) {
  const { language } = useDashboardLanguage();
  const status = describeMarketplaceSourceSyncStatus(source, language);
  const normalized = source.last_sync_status?.toLowerCase() ?? "";
  const tone = !source.last_sync_status
    ? "neutral"
    : normalized.includes("success") ||
        normalized.includes("synced") ||
        normalized.includes("ready") ||
        normalized.includes("ok")
      ? "success"
      : normalized.includes("fail") || normalized.includes("error")
        ? "warning"
        : "neutral";
  return <StatusBadge label={status} tone={tone} showDot={false} />;
}

export function ExtensionSection({
  id,
  title,
  description,
  children,
}: {
  id?: string;
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <Surface id={id} className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
        {description ? <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{description}</p> : null}
      </div>
      {children}
    </Surface>
  );
}

export function DetailFactGrid({
  facts,
}: {
  facts: Array<{ label: string; value: string; mono?: boolean }>;
}) {
  return (
    <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {facts.map((fact) => (
        <div
          key={fact.label}
          className="min-w-0 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3"
        >
          <dt className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
            {fact.label}
          </dt>
          <dd
            className={`mt-2 text-sm font-medium text-[var(--text-primary)] ${
              fact.mono ? "break-all font-mono text-xs" : "[overflow-wrap:anywhere]"
            }`}
          >
            {fact.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function SourceObservabilityList({
  sources,
  emptyText,
}: {
  sources: MarketplaceSourceRecord[];
  emptyText: string;
}) {
  const { language, t } = useDashboardLanguage();

  if (sources.length === 0) {
    return <p className="text-sm text-[var(--text-secondary)]">{emptyText}</p>;
  }

  return (
    <div className="space-y-3">
      {sources.map((source) => (
        <Surface
          key={source.source_id}
          tone="muted"
          padding="compact"
          className="flex flex-wrap items-start justify-between gap-3"
        >
          <div className="min-w-0">
            <div className="text-sm font-semibold text-[var(--text-primary)]">{source.display_name}</div>
            <div className="mt-1 break-all font-mono text-xs text-[var(--text-secondary)]">{source.source_id}</div>
            <div className="mt-2 text-sm text-[var(--text-secondary)]">
              {source.base_url ?? t("extensions.card.localOrBuiltInSource")}
            </div>
          </div>
          <div className="space-y-2 text-right">
            <SourceSyncBadge source={source} />
            <div className="text-xs text-[var(--text-secondary)]">
              {source.last_sync_at
                ? t("extensions.card.lastSync", { time: formatDashboardDateTime(language, source.last_sync_at) })
                : t("extensions.card.noSyncTimestamp")}
            </div>
            <div className="text-xs text-[var(--text-secondary)]">
              {source.requires_auth ? t("extensions.card.requiresAuth") : t("extensions.card.noAuthRequired")}
            </div>
          </div>
        </Surface>
      ))}
    </div>
  );
}

function CompactFact({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="min-w-0 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <dt className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
        {label}
      </dt>
      <dd
        className={`mt-2 text-sm text-[var(--text-primary)] ${
          mono ? "break-all font-mono text-xs" : "[overflow-wrap:anywhere]"
        }`}
      >
        {value}
      </dd>
    </div>
  );
}
