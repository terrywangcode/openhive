"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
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
  describeReviewStatus,
  findMarketplaceSource,
  findExtensionHubEntry,
  formatExtensionLabel,
} from "@/lib/extensions-hub";

export default function ExtensionDetailClientPage() {
  const params = useParams<{ extensionId: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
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
      setActionError(error instanceof Error ? error : new Error("Failed to install extension."));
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
      setActionError(error instanceof Error ? error : new Error("Failed to update extension state."));
    },
  });

  if (effectiveLoading || !effectiveUser) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="text-sm text-slate-500">Loading extension detail...</div>
      </div>
    );
  }

  if (catalogQuery.isPending || installedQuery.isPending || sourcesQuery.isPending) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="rounded-3xl border border-slate-200 bg-white px-6 py-10 text-sm text-slate-500 shadow-sm">
          Loading extension detail...
        </div>
      </div>
    );
  }

  const loadError = catalogQuery.error ?? installedQuery.error ?? sourcesQuery.error;
  if (loadError || !entry) {
    return (
      <div className="mx-auto max-w-7xl space-y-4 px-4 py-8 sm:px-6 lg:px-8">
        <Link href="/extensions" className="text-sm font-medium text-slate-600 hover:text-slate-900">
          ← Back to Extension Hub
        </Link>
        <div className="rounded-3xl border border-red-200 bg-white px-6 py-10 shadow-sm">
          <h1 className="text-xl font-semibold text-slate-900">Extension not found</h1>
          <p className="mt-2 text-sm text-slate-600">
            {loadError instanceof Error
              ? loadError.message
              : `No catalog entry exists for ${extensionId}.`}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-8 px-4 py-8 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/extensions" className="text-sm font-medium text-slate-600 hover:text-slate-900">
          ← Back to Extension Hub
        </Link>
        <ExtensionStatusBadge entry={entry} />
      </div>

      <section className="overflow-hidden rounded-[2rem] border border-slate-200 bg-[linear-gradient(135deg,#fffaf0_0%,#f8fbff_40%,#eef6ff_100%)] p-6 shadow-sm shadow-slate-200/70 sm:p-8">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="max-w-3xl">
            <div className="flex flex-wrap gap-2">
              <ExtensionTypeBadge value={entry.catalog.extension_type} />
              <ExtensionSourceBadge value={entry.catalog.source_type} />
              <ExtensionTrustBadge value={entry.catalog.trust_tier} />
              <ExtensionReviewBadge value={entry.catalog.review_status} />
            </div>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-slate-900">
              {entry.catalog.display_name}
            </h1>
            <p className="mt-2 font-mono text-xs text-slate-500">{entry.catalog.extension_id}</p>
            <p className="mt-4 text-sm leading-6 text-slate-600">{entry.catalog.description}</p>
          </div>

          <div className="flex flex-wrap gap-3">
            {!entry.installed ? (
              <button
                type="button"
                onClick={() => {
                  setActionError(null);
                  installMutation.mutate();
                }}
                disabled={installMutation.isPending}
                className="inline-flex rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-400"
              >
                {installMutation.isPending ? "Installing..." : "Install"}
              </button>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setActionError(null);
                  enableMutation.mutate();
                }}
                disabled={enableMutation.isPending}
                className={`inline-flex rounded-full px-4 py-2 text-sm font-medium transition-colors ${
                  entry.installed.enabled
                    ? "border border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100"
                    : "bg-emerald-600 text-white hover:bg-emerald-700"
                } disabled:cursor-not-allowed disabled:opacity-60`}
              >
                {enableMutation.isPending ? "Saving..." : (entry.installed.enabled ? "Disable" : "Enable")}
              </button>
            )}
            {entry.catalog.docs_url && (
              <a
                href={entry.catalog.docs_url}
                className="inline-flex rounded-full border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:border-slate-400 hover:bg-slate-50"
              >
                Open docs
              </a>
            )}
          </div>
        </div>
      </section>

      <ExtensionActionError error={(actionError ?? (loadError as Error | null))} />

      <ExtensionSection
        title="Overview"
        description="The operational snapshot combines catalog metadata with this instance's install state."
      >
        <DetailFactGrid
          facts={[
            { label: "Version", value: entry.catalog.version, mono: true },
            { label: "Publisher", value: entry.catalog.publisher },
            { label: "Runtime", value: formatExtensionLabel(entry.catalog.runtime) },
            {
              label: "Installed state",
              value: entry.installed
                ? (entry.installed.enabled ? "Installed and enabled" : "Installed and disabled")
                : "Not installed",
            },
          ]}
        />
      </ExtensionSection>

      <div className="grid gap-6 xl:grid-cols-2">
        <ExtensionSection
          title="Source"
          description="Where this catalog entry came from and which local source identifier it resolves through."
        >
          <DetailFactGrid
            facts={[
              { label: "Source type", value: formatExtensionLabel(entry.catalog.source_type) },
              { label: "Source id", value: entry.catalog.source_id, mono: true },
              { label: "Install ref", value: entry.catalog.install_ref ?? "Not published", mono: true },
              { label: "Docs url", value: entry.catalog.docs_url ?? "No docs link", mono: true },
            ]}
          />
        </ExtensionSection>

        <ExtensionSection
          title="Trust and review"
          description="Trust tier and review status stay visible so operators can quickly judge promotion readiness."
        >
          <DetailFactGrid
            facts={[
              { label: "Trust tier", value: formatExtensionLabel(entry.catalog.trust_tier) },
              { label: "Review status", value: describeReviewStatus(entry.catalog.review_status) },
              {
                label: "Operational stance",
                value: entry.catalog.trust_tier === "first_party"
                  ? "Ready for first-party rollout"
                  : "Review before broader activation",
              },
              {
                label: "Install guidance",
                value: entry.installed?.enabled
                  ? "Already active in this instance"
                  : "Install first, then enable when ready",
              },
            ]}
          />
        </ExtensionSection>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <ExtensionSection
          title="Source observability"
          description="Source sync state stays visible on the detail page so rollout questions can be answered without leaving the hub."
        >
          <SourceObservabilityList
            sources={sourceRecord ? [sourceRecord] : []}
            emptyText="No source observability record is available for this extension yet."
          />
        </ExtensionSection>

        <ExtensionSection
          title="Governance context"
          description="Use this snapshot to judge rollout readiness, review posture, and operator follow-up."
        >
          <DetailFactGrid
            facts={[
              { label: "Review status", value: describeReviewStatus(entry.catalog.review_status) },
              {
                label: "Required capabilities",
                value: String((entry.catalog.capabilities_required ?? []).length),
              },
              {
                label: "Published channels",
                value: String((entry.catalog.supported_channel_providers ?? []).length),
              },
              {
                label: "Audit next step",
                value: "Audit log tracks install and enable events",
              },
            ]}
          />
          <div className="mt-4">
            <Link
              href="/audit"
              className="inline-flex rounded-full border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:border-slate-400 hover:bg-slate-50"
            >
              Open audit log
            </Link>
          </div>
        </ExtensionSection>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <ExtensionSection
          title="Capabilities"
          description="Capabilities surface the contract this extension adds or depends on."
        >
            <CapabilityList
              title="Provides"
              items={entry.catalog.capabilities_provided ?? []}
              emptyText="This preview entry does not publish explicit provided capabilities yet."
            />
            <CapabilityList
              title="Requires"
              items={entry.catalog.capabilities_required ?? []}
              emptyText="No explicit capability prerequisites are declared."
            />
        </ExtensionSection>

        <ExtensionSection
          title="Channels"
          description="Channel compatibility stays separate from trust so operators can match extensions to deployment channels."
        >
          {(entry.catalog.supported_channel_providers ?? []).length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {(entry.catalog.supported_channel_providers ?? []).map((provider) => (
                <span
                  key={provider}
                  className="inline-flex rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-semibold text-slate-700"
                >
                  {formatExtensionLabel(provider)}
                </span>
              ))}
            </div>
          ) : (
            <p className="text-sm text-slate-600">No channel provider constraints are published.</p>
          )}
        </ExtensionSection>
      </div>

      <ExtensionSection
        title="Install state"
        description="The Extension Hub keeps the local install record alongside catalog metadata so install and enable actions can be driven from one screen."
      >
        <DetailFactGrid
          facts={[
            {
              label: "Install state",
              value: entry.installed?.install_state ?? "not_installed",
              mono: Boolean(entry.installed),
            },
            {
              label: "Enabled",
              value: entry.installed ? String(entry.installed.enabled) : "false",
            },
            {
              label: "Installed at",
              value: entry.installed?.installed_at ?? "Not installed",
              mono: Boolean(entry.installed),
            },
            {
              label: "Installed by",
              value: entry.installed?.installed_by ?? "Not installed",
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
    <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      {items.length > 0 ? (
        <ul className="mt-3 space-y-2">
          {items.map((item) => (
            <li key={item} className="rounded-xl border border-white bg-white px-3 py-2 font-mono text-xs text-slate-700">
              {item}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-sm text-slate-600">{emptyText}</p>
      )}
    </div>
  );
}
