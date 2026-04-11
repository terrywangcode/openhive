"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ExtensionActionError,
  ExtensionCatalogCard,
  ExtensionSourceBadge,
  ExtensionTrustBadge,
  ExtensionTypeBadge,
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
} from "@/lib/extensions-hub";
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

  const entries = useMemo(
    () => buildExtensionHubEntries(catalogQuery.data?.items ?? [], installedQuery.data?.items ?? []),
    [catalogQuery.data?.items, installedQuery.data?.items],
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
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="text-sm text-slate-500">Loading Extension Hub...</div>
      </div>
    );
  }

  const isPending = catalogQuery.isPending || installedQuery.isPending;
  const loadError = catalogQuery.error ?? installedQuery.error;
  const installedCount = entries.filter((entry) => entry.installed).length;
  const enabledCount = entries.filter((entry) => entry.installed?.enabled).length;

  return (
    <div
      data-testid="extensions-page-container"
      className="mx-auto max-w-7xl space-y-8 px-4 py-8 sm:px-6 lg:px-8"
    >
      <section className="overflow-hidden rounded-[2rem] border border-slate-200 bg-[radial-gradient(circle_at_top_left,_rgba(59,130,246,0.14),_transparent_35%),linear-gradient(135deg,#fffdf7_0%,#f8fbff_45%,#eef6ff_100%)] p-6 shadow-sm shadow-slate-200/70 sm:p-8">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-3xl">
            <div className="inline-flex rounded-full border border-slate-300 bg-white/80 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-600">
              Marketplace Local
            </div>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-slate-900">
              Extension Hub
            </h1>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              Browse built-in and imported extensions in one place, compare trust and source
              signals, then install or enable the exact version you want to make available to
              projects and agents.
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <SummaryCard label="Catalog entries" value={String(catalogQuery.data?.total ?? 0)} />
            <SummaryCard label="Installed here" value={String(installedCount)} accent="amber" />
            <SummaryCard label="Enabled now" value={String(enabledCount)} accent="emerald" />
          </div>
        </div>
      </section>

      <section className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm shadow-slate-200/70">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Filters</h2>
            <p className="mt-1 text-sm text-slate-600">
              Slice the merged catalog by type, source, trust tier, or a direct search query.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setTypeFilter("");
              setSourceFilter("");
              setTrustFilter("");
              setSearchQuery("");
            }}
            className="inline-flex rounded-full border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:border-slate-400 hover:bg-slate-50"
          >
            Clear filters
          </button>
        </div>

        <div className="mt-5 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <FilterSelect
            label="Type"
            value={typeFilter}
            onChange={(value) => setTypeFilter(value as ExtensionCatalogRecord["extension_type"] | "")}
            options={EXTENSION_TYPE_OPTIONS.map((value) => ({
              value,
              label: formatExtensionLabel(value),
            }))}
          />
          <FilterSelect
            label="Source"
            value={sourceFilter}
            onChange={(value) => setSourceFilter(value as ExtensionCatalogRecord["source_type"] | "")}
            options={EXTENSION_SOURCE_OPTIONS.map((value) => ({
              value,
              label: formatExtensionLabel(value),
            }))}
          />
          <FilterSelect
            label="Trust tier"
            value={trustFilter}
            onChange={(value) => setTrustFilter(value as ExtensionCatalogRecord["trust_tier"] | "")}
            options={EXTENSION_TRUST_OPTIONS.map((value) => ({
              value,
              label: formatExtensionLabel(value),
            }))}
          />
          <label className="block text-sm font-medium text-slate-700">
            Search
            <input
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder="Name, publisher, source..."
              className="mt-2 w-full rounded-2xl border border-slate-300 px-4 py-3 text-sm text-slate-900 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
            />
          </label>
        </div>
      </section>

      <ExtensionActionError error={(actionError ?? (loadError as Error | null))} />

      {isPending ? (
        <div className="rounded-3xl border border-slate-200 bg-white px-6 py-10 text-sm text-slate-500 shadow-sm">
          Loading catalog...
        </div>
      ) : entries.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-slate-300 bg-white px-6 py-10 text-center shadow-sm">
          <div className="text-lg font-semibold text-slate-900">No extensions match these filters.</div>
          <p className="mt-2 text-sm text-slate-600">
            Try a wider source or trust view to compare built-in and imported packages together.
          </p>
        </div>
      ) : (
        <section className="space-y-4">
          <div className="flex items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">Merged catalog</h2>
              <p className="mt-1 text-sm text-slate-600">
                Installed extensions stay pinned to the top so operators can see what is already
                active in this instance.
              </p>
            </div>
            <span className="text-sm text-slate-500">
              {entries.length} result{entries.length !== 1 ? "s" : ""}
            </span>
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

      <section className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm shadow-slate-200/70">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Trust model at a glance</h2>
            <p className="mt-1 text-sm text-slate-600">
              Trust and source stay visible in every card so operators do not have to guess where
              a package came from or how tightly it is reviewed.
            </p>
          </div>
          <Link
            href="/extensions/plugin.alpha"
            className="inline-flex rounded-full border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:border-slate-400 hover:bg-slate-50"
          >
            Open sample detail
          </Link>
        </div>
        <div className="mt-5 flex flex-wrap gap-3">
          <ExtensionTypeBadge value="bundle" />
          <ExtensionSourceBadge value="local_upload" />
          <ExtensionTrustBadge value="verified_public" />
        </div>
      </section>
    </div>
  );
}

function SummaryCard({
  label,
  value,
  accent = "slate",
}: {
  label: string;
  value: string;
  accent?: "slate" | "amber" | "emerald";
}) {
  const accentClass = accent === "amber"
    ? "border-amber-200 bg-amber-50 text-amber-900"
    : accent === "emerald"
      ? "border-emerald-200 bg-emerald-50 text-emerald-900"
      : "border-slate-200 bg-white/80 text-slate-900";

  return (
    <div className={`min-w-[11rem] rounded-3xl border px-4 py-4 ${accentClass}`}>
      <div className="text-[11px] font-semibold uppercase tracking-[0.16em] opacity-75">{label}</div>
      <div className="mt-2 text-2xl font-semibold">{value}</div>
    </div>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>;
}) {
  return (
    <label className="block text-sm font-medium text-slate-700">
      {label}
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="mt-2 w-full rounded-2xl border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
      >
        <option value="">All {label.toLowerCase()}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}
