"use client";

import type { ReactNode } from "react";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import type { ApiError } from "@/lib/api";
import {
  describeMarketplaceSourceSyncStatus,
  describeReviewStatus,
  describeInstallStatus,
  formatExtensionLabel,
  type ExtensionHubEntry,
} from "@/lib/extensions-hub";
import type { MarketplaceSourceRecord } from "@/types/api";

type ExtensionActionButtonsProps = {
  entry: ExtensionHubEntry;
  detailHref: string;
  installPending: boolean;
  togglePending: boolean;
  onInstall: () => void;
  onToggleEnabled: () => void;
};

export function ExtensionCatalogCard({
  entry,
  detailHref,
  installPending,
  togglePending,
  onInstall,
  onToggleEnabled,
}: ExtensionActionButtonsProps) {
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

      <dl className="grid gap-3 sm:grid-cols-2">
        <CompactFact label="Version" value={entry.catalog.version} mono />
        <CompactFact label="Publisher" value={entry.catalog.publisher} />
        <CompactFact
          label="Channels"
          value={(entry.catalog.supported_channel_providers ?? []).length > 0
            ? (entry.catalog.supported_channel_providers ?? []).join(", ")
            : "No channel constraints"}
        />
        <CompactFact label="Runtime" value={formatExtensionLabel(entry.catalog.runtime)} />
      </dl>

      <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
              Governance context
            </div>
            <div className="mt-2 text-sm text-[var(--text-secondary)]">
              Review status:{" "}
              <span className="font-medium text-[var(--text-primary)]">
                {describeReviewStatus(entry.catalog.review_status)}
              </span>
            </div>
          </div>
          <div className="text-sm text-[var(--text-secondary)]">
            {requiredCapabilityCount} required capabilit{requiredCapabilityCount === 1 ? "y" : "ies"}
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <ActionLink href={detailHref} variant="subtle" className="px-3">
          View details
        </ActionLink>
        {!entry.installed ? (
          <Button type="button" size="sm" onClick={onInstall} disabled={installPending}>
            {installPending ? "Installing..." : "Install"}
          </Button>
        ) : (
          <Button
            type="button"
            onClick={onToggleEnabled}
            disabled={togglePending}
            size="sm"
            className={`${
              entry.installed.enabled
                ? "border-amber-300 bg-amber-50 text-amber-900 hover:border-amber-300 hover:bg-amber-100 hover:text-amber-900"
                : "border-emerald-700 bg-emerald-700 text-white hover:border-emerald-800 hover:bg-emerald-800"
            }`}
          >
            {togglePending ? "Saving..." : (entry.installed.enabled ? "Disable" : "Enable")}
          </Button>
        )}
      </div>
    </Surface>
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
  const tone = !entry.installed ? "neutral" : entry.installed.enabled ? "success" : "warning";
  return <StatusBadge label={describeInstallStatus(entry)} tone={tone} showDot={false} />;
}

export function ExtensionTypeBadge({ value }: { value: string }) {
  return <Chip tone="info" className="uppercase tracking-[0.14em]">{formatExtensionLabel(value)}</Chip>;
}

export function ExtensionSourceBadge({ value }: { value: string }) {
  return <Chip tone="neutral" className="uppercase tracking-[0.14em]">{formatExtensionLabel(value)}</Chip>;
}

export function ExtensionTrustBadge({ value }: { value: string }) {
  const tone = value === "first_party"
    ? "success"
    : value === "verified_public" || value === "private_signed"
      ? "warning"
      : "danger";
  return <Chip tone={tone} className="uppercase tracking-[0.14em]">{formatExtensionLabel(value)}</Chip>;
}

export function ExtensionReviewBadge({ value }: { value: string }) {
  const tone = value === "first_party"
    ? "success"
    : value === "approved" || value === "verified"
      ? "info"
      : "warning";
  return <Chip tone={tone} className="uppercase tracking-[0.14em]">{describeReviewStatus(value)}</Chip>;
}

export function SourceSyncBadge({ source }: { source: MarketplaceSourceRecord }) {
  const status = describeMarketplaceSourceSyncStatus(source);
  const tone = status === "Synced successfully"
    ? "success"
    : status === "Sync needs attention"
      ? "warning"
      : "neutral";
  return <StatusBadge label={status} tone={tone} showDot={false} />;
}

export function ExtensionSection({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <Surface className="space-y-4">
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
              {source.base_url ?? "Local or built-in source"}
            </div>
          </div>
          <div className="space-y-2 text-right">
            <SourceSyncBadge source={source} />
            <div className="text-xs text-[var(--text-secondary)]">
              {source.last_sync_at ? `Last sync ${source.last_sync_at}` : "No sync timestamp yet"}
            </div>
            <div className="text-xs text-[var(--text-secondary)]">
              {source.requires_auth ? "Requires auth" : "No auth required"}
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
