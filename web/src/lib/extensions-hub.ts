import type {
  ExtensionCatalogRecord,
  InstalledExtensionRecord,
  InstallExtensionRequest,
  MarketplaceSourceRecord,
  MarketplaceSourceType,
} from "@/types/api";

export type ExtensionHubEntry = {
  catalog: ExtensionCatalogRecord;
  installed: InstalledExtensionRecord | null;
};

export type ExtensionCatalogFilters = {
  type?: ExtensionCatalogRecord["extension_type"];
  sourceType?: ExtensionCatalogRecord["source_type"];
  trustTier?: ExtensionCatalogRecord["trust_tier"];
  installed?: boolean;
  enabled?: boolean;
  q?: string;
  channelProvider?: string;
};

export type GovernanceSummary = {
  total: number;
  installed: number;
  enabled: number;
  reviewReady: number;
  needsReview: number;
};

export type MarketplaceSourceSummary = {
  total: number;
  healthy: number;
  warning: number;
  requiresAuth: number;
};

export const EXTENSION_TYPE_OPTIONS: ExtensionCatalogRecord["extension_type"][] = [
  "plugin",
  "skill_pack",
  "bundle",
  "blueprint",
];

export const EXTENSION_SOURCE_OPTIONS: MarketplaceSourceType[] = [
  "built_in",
  "community_registry",
  "private_registry",
  "local_upload",
];

export const EXTENSION_TRUST_OPTIONS: ExtensionCatalogRecord["trust_tier"][] = [
  "first_party",
  "verified_public",
  "private_signed",
  "private_unreviewed",
  "experimental",
];

export function buildInstalledIndex(
  items: InstalledExtensionRecord[],
): Map<string, InstalledExtensionRecord> {
  return new Map(items.map((item) => [item.extension_id, item]));
}

export function buildExtensionHubEntries(
  catalog: ExtensionCatalogRecord[],
  installed: InstalledExtensionRecord[],
): ExtensionHubEntry[] {
  const installedIndex = buildInstalledIndex(installed);

  return [...catalog]
    .sort((left, right) => left.display_name.localeCompare(right.display_name))
    .map((catalogEntry) => ({
      catalog: catalogEntry,
      installed: installedIndex.get(catalogEntry.extension_id) ?? null,
    }))
    .sort((left, right) => {
      if (left.installed && !right.installed) return -1;
      if (!left.installed && right.installed) return 1;
      return left.catalog.display_name.localeCompare(right.catalog.display_name);
    });
}

export function findExtensionHubEntry(
  catalog: ExtensionCatalogRecord[],
  installed: InstalledExtensionRecord[],
  extensionId: string,
): ExtensionHubEntry | null {
  const entry = catalog.find((item) => item.extension_id === extensionId);
  if (!entry) {
    return null;
  }

  return {
    catalog: entry,
    installed: buildInstalledIndex(installed).get(extensionId) ?? null,
  };
}

export function findMarketplaceSource(
  sources: MarketplaceSourceRecord[],
  sourceId: string,
): MarketplaceSourceRecord | null {
  return sources.find((item) => item.source_id === sourceId) ?? null;
}

export function filterExtensionCatalog(
  catalog: ExtensionCatalogRecord[],
  installed: InstalledExtensionRecord[],
  filters: ExtensionCatalogFilters,
): ExtensionCatalogRecord[] {
  const installedIndex = buildInstalledIndex(installed);
  const normalizedQuery = filters.q?.trim().toLowerCase();

  return catalog.filter((item) => {
    const installedRecord = installedIndex.get(item.extension_id) ?? null;

    if (filters.type && item.extension_type !== filters.type) return false;
    if (filters.sourceType && item.source_type !== filters.sourceType) return false;
    if (filters.trustTier && item.trust_tier !== filters.trustTier) return false;
    if (filters.installed !== undefined && Boolean(installedRecord) !== filters.installed) return false;
    if (filters.enabled !== undefined && (installedRecord?.enabled ?? false) !== filters.enabled) return false;
    if (
      filters.channelProvider &&
      !(item.supported_channel_providers ?? []).includes(filters.channelProvider)
    ) {
      return false;
    }
    if (!normalizedQuery) return true;

    const haystacks = [
      item.extension_id,
      item.display_name,
      item.description,
      item.publisher,
      item.source_id,
    ];

    return haystacks.some((value) => value.toLowerCase().includes(normalizedQuery));
  });
}

export function createInstalledExtensionRecord(
  catalog: ExtensionCatalogRecord[],
  installed: InstalledExtensionRecord[],
  request: InstallExtensionRequest,
  installedBy: string,
): InstalledExtensionRecord {
  const existing = installed.find((item) => item.extension_id === request.extension_id);
  if (existing) {
    return existing;
  }

  const catalogEntry = catalog.find(
    (item) =>
      item.extension_id === request.extension_id &&
      item.version === request.version &&
      item.source_id === request.source_id,
  );

  return {
    extension_id: request.extension_id,
    version: request.version,
    installed_from_source_id: request.source_id,
    installed_from_source_type: catalogEntry?.source_type ?? "local_upload",
    install_state: "installed",
    enabled: false,
    installed_at: new Date().toISOString(),
    installed_by: installedBy,
    local_runtime_ref: catalogEntry?.install_ref ?? null,
    error: null,
  };
}

export function upsertInstalledExtension(
  installed: InstalledExtensionRecord[],
  nextRecord: InstalledExtensionRecord,
): InstalledExtensionRecord[] {
  const withoutCurrent = installed.filter((item) => item.extension_id !== nextRecord.extension_id);
  return [...withoutCurrent, nextRecord].sort((left, right) =>
    left.extension_id.localeCompare(right.extension_id)
  );
}

export function setInstalledExtensionEnabled(
  installed: InstalledExtensionRecord[],
  extensionId: string,
  enabled: boolean,
): InstalledExtensionRecord | null {
  const current = installed.find((item) => item.extension_id === extensionId);
  if (!current) {
    return null;
  }

  return {
    ...current,
    enabled,
  };
}

export function formatExtensionLabel(value: string): string {
  return value
    .split("_")
    .map((segment) => segment.charAt(0).toUpperCase() + segment.slice(1))
    .join(" ");
}

export function describeReviewStatus(reviewStatus: string): string {
  if (reviewStatus === "first_party") {
    return "First-party reviewed";
  }
  if (reviewStatus === "approved") {
    return "Approved for rollout";
  }
  if (reviewStatus === "verified") {
    return "Verified";
  }
  return formatExtensionLabel(reviewStatus);
}

export function describeInstallStatus(entry: ExtensionHubEntry): string {
  if (!entry.installed) {
    return "Available to install";
  }
  if (entry.installed.enabled) {
    return "Installed and enabled";
  }
  return "Installed and disabled";
}

export function summarizeExtensionGovernance(entries: ExtensionHubEntry[]): GovernanceSummary {
  return entries.reduce<GovernanceSummary>(
    (summary, entry) => {
      summary.total += 1;
      if (entry.installed) {
        summary.installed += 1;
      }
      if (entry.installed?.enabled) {
        summary.enabled += 1;
      }
      if (
        entry.catalog.review_status === "first_party" ||
        entry.catalog.review_status === "approved" ||
        entry.catalog.review_status === "verified"
      ) {
        summary.reviewReady += 1;
      } else {
        summary.needsReview += 1;
      }
      return summary;
    },
    {
      total: 0,
      installed: 0,
      enabled: 0,
      reviewReady: 0,
      needsReview: 0,
    },
  );
}

export function describeMarketplaceSourceSyncStatus(source: MarketplaceSourceRecord): string {
  if (!source.last_sync_status) {
    return source.source_type === "local_upload" ? "Local packages update on upload" : "No sync recorded yet";
  }

  const normalized = source.last_sync_status.toLowerCase();
  if (
    normalized.includes("success") ||
    normalized.includes("synced") ||
    normalized.includes("ready") ||
    normalized.includes("ok")
  ) {
    return "Synced successfully";
  }
  if (normalized.includes("fail") || normalized.includes("error")) {
    return "Sync needs attention";
  }
  return formatExtensionLabel(source.last_sync_status);
}

export function summarizeMarketplaceSources(sources: MarketplaceSourceRecord[]): MarketplaceSourceSummary {
  return sources.reduce<MarketplaceSourceSummary>(
    (summary, source) => {
      const status = describeMarketplaceSourceSyncStatus(source);
      summary.total += 1;
      if (source.requires_auth) {
        summary.requiresAuth += 1;
      }
      if (status === "Sync needs attention") {
        summary.warning += 1;
      } else if (status === "Synced successfully" || source.source_type === "local_upload") {
        summary.healthy += 1;
      }
      return summary;
    },
    {
      total: 0,
      healthy: 0,
      warning: 0,
      requiresAuth: 0,
    },
  );
}

export function parseBooleanQueryParam(value: string | null): boolean | undefined {
  if (value === "true") return true;
  if (value === "false") return false;
  return undefined;
}
