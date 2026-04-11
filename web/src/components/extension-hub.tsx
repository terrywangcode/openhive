"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import type { ApiError } from "@/lib/api";
import {
  describeInstallStatus,
  formatExtensionLabel,
  type ExtensionHubEntry,
} from "@/lib/extensions-hub";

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
  return (
    <article className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm shadow-slate-200/70 transition-shadow hover:shadow-md">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <ExtensionTypeBadge value={entry.catalog.extension_type} />
            <ExtensionSourceBadge value={entry.catalog.source_type} />
            <ExtensionTrustBadge value={entry.catalog.trust_tier} />
          </div>
          <div>
            <h2 className="text-xl font-semibold text-slate-900">{entry.catalog.display_name}</h2>
            <p className="mt-1 font-mono text-xs text-slate-500">{entry.catalog.extension_id}</p>
          </div>
        </div>
        <ExtensionStatusBadge entry={entry} />
      </div>

      <p className="mt-4 text-sm leading-6 text-slate-600">{entry.catalog.description}</p>

      <dl className="mt-5 grid gap-3 sm:grid-cols-2">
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

      <div className="mt-5 flex flex-wrap items-center gap-3">
        <Link
          href={detailHref}
          className="inline-flex rounded-full border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:border-slate-400 hover:bg-slate-50"
        >
          View details
        </Link>
        {!entry.installed ? (
          <button
            type="button"
            onClick={onInstall}
            disabled={installPending}
            className="inline-flex rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-400"
          >
            {installPending ? "Installing..." : "Install"}
          </button>
        ) : (
          <button
            type="button"
            onClick={onToggleEnabled}
            disabled={togglePending}
            className={`inline-flex rounded-full px-4 py-2 text-sm font-medium transition-colors ${
              entry.installed.enabled
                ? "border border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100"
                : "bg-emerald-600 text-white hover:bg-emerald-700"
            } disabled:cursor-not-allowed disabled:opacity-60`}
          >
            {togglePending ? "Saving..." : (entry.installed.enabled ? "Disable" : "Enable")}
          </button>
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
    <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
      {error.message}
    </div>
  );
}

export function ExtensionStatusBadge({ entry }: { entry: ExtensionHubEntry }) {
  const tone = !entry.installed
    ? "border-slate-200 bg-slate-100 text-slate-700"
    : entry.installed.enabled
      ? "border-emerald-200 bg-emerald-50 text-emerald-800"
      : "border-amber-200 bg-amber-50 text-amber-800";

  return (
    <span className={`inline-flex rounded-full border px-3 py-1 text-xs font-semibold ${tone}`}>
      {describeInstallStatus(entry)}
    </span>
  );
}

export function ExtensionTypeBadge({ value }: { value: string }) {
  return (
    <span className="inline-flex rounded-full border border-sky-200 bg-sky-50 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-sky-800">
      {formatExtensionLabel(value)}
    </span>
  );
}

export function ExtensionSourceBadge({ value }: { value: string }) {
  return (
    <span className="inline-flex rounded-full border border-violet-200 bg-violet-50 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-violet-800">
      {formatExtensionLabel(value)}
    </span>
  );
}

export function ExtensionTrustBadge({ value }: { value: string }) {
  const tone = value === "first_party"
    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
    : value === "verified_public" || value === "private_signed"
      ? "border-amber-200 bg-amber-50 text-amber-900"
      : "border-rose-200 bg-rose-50 text-rose-800";

  return (
    <span className={`inline-flex rounded-full border px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.14em] ${tone}`}>
      {formatExtensionLabel(value)}
    </span>
  );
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
    <section className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm shadow-slate-200/70">
      <div className="mb-4">
        <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
        {description && <p className="mt-1 text-sm leading-6 text-slate-600">{description}</p>}
      </div>
      {children}
    </section>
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
        <div key={fact.label} className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
          <dt className="text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
            {fact.label}
          </dt>
          <dd className={`mt-2 text-sm font-medium text-slate-900 ${fact.mono ? "font-mono" : ""}`}>
            {fact.value}
          </dd>
        </div>
      ))}
    </dl>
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
    <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
      <dt className="text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
        {label}
      </dt>
      <dd className={`mt-2 text-sm text-slate-900 ${mono ? "font-mono" : ""}`}>{value}</dd>
    </div>
  );
}
