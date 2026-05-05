"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { Surface } from "@/components/ui/surface";
import { projectsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ConnectorDescriptorRecord, ConnectorTargetBindingRecord, SourceBindingRecord } from "@/types/api";

const LOCAL_RECORD_CONNECTOR_ID = "local_record";
const LOCAL_RECORD_CAPABILITY_ID = "local_record.action";
const LOCAL_RECORD_ALLOWED_ACTION = "record_approved_action";
const DEFAULT_LOCAL_RECORD_BINDING_ID = "local_record.default";
const FIXTURE_PUBLISH_CONNECTOR_ID = "fixture.publish";
const FIXTURE_PUBLISH_CAPABILITY_ID = "fixture.publish.create";
const FIXTURE_PUBLISH_ALLOWED_ACTION = "publish_artifact";
const FIXTURE_PUBLISH_BINDING_ID = "fixture.publish.default";
const FIXTURE_SOURCE_CONNECTOR_ID = "fixture.source";
const FIXTURE_SOURCE_BINDING_ID = "fixture.source.default";
const FIXTURE_SOURCE_TYPE = "market_signal";
const FIXTURE_SOURCE_PACK_ID = "market_intelligence";

export function ProjectConnectorSettingsSection({
  projectId,
  surfaceId = "project-connectors",
}: {
  projectId: string;
  surfaceId?: string | undefined;
}) {
  const { user } = useAuth();
  const { t } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const isAdmin = user?.role === "admin";
  const settingsQuery = useQuery({
    queryKey: ["project-connectors", projectId],
    queryFn: () => projectsApi.getConnectors(projectId),
  });
  const settings = settingsQuery.data;
  const installedConnectorIds = new Set((settings?.installations ?? []).map((item) => item.connector_id));
  const localRecordBinding = (settings?.target_bindings ?? []).find(
    (binding) => binding.binding_id === DEFAULT_LOCAL_RECORD_BINDING_ID,
  );
  const fixturePublishBinding = (settings?.target_bindings ?? []).find(
    (binding) => binding.binding_id === FIXTURE_PUBLISH_BINDING_ID,
  );
  const fixtureSourceBinding = (settings?.source_bindings ?? []).find(
    (binding) => binding.binding_id === FIXTURE_SOURCE_BINDING_ID,
  );

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["project-connectors", projectId] });
  };

  const installMutation = useMutation({
    mutationFn: (connectorId: string) => projectsApi.installConnector(projectId, { connector_id: connectorId }),
    onSuccess: refresh,
  });
  const createLocalBindingMutation = useMutation({
    mutationFn: () => projectsApi.createConnectorTargetBinding(projectId, {
      binding_id: DEFAULT_LOCAL_RECORD_BINDING_ID,
      connector_id: LOCAL_RECORD_CONNECTOR_ID,
      capability_id: LOCAL_RECORD_CAPABILITY_ID,
      target_type: "project_workspace",
      target_ref: { scope: "project_workspace" },
      display_name: t("projectSettings.connectors.localRecordDefaultName"),
      allowed_actions: [LOCAL_RECORD_ALLOWED_ACTION],
      approval_policy: { policy_ref: "default.business_action" },
      enabled: true,
    }),
    onSuccess: refresh,
  });
  const createFixturePublishBindingMutation = useMutation({
    mutationFn: () => projectsApi.createConnectorTargetBinding(projectId, {
      binding_id: FIXTURE_PUBLISH_BINDING_ID,
      connector_id: FIXTURE_PUBLISH_CONNECTOR_ID,
      capability_id: FIXTURE_PUBLISH_CAPABILITY_ID,
      target_type: "fixture_publish_space",
      target_ref: { channel: "fixture.default" },
      display_name: t("projectSettings.connectors.fixturePublishDefaultName"),
      allowed_actions: [FIXTURE_PUBLISH_ALLOWED_ACTION],
      approval_policy: { policy_ref: "default.business_action" },
      enabled: true,
    }),
    onSuccess: refresh,
  });
  const toggleBindingMutation = useMutation({
    mutationFn: (binding: ConnectorTargetBindingRecord) => projectsApi.updateConnectorTargetBinding(
      projectId,
      binding.binding_id,
      { enabled: !binding.enabled },
    ),
    onSuccess: refresh,
  });
  const createFixtureSourceBindingMutation = useMutation({
    mutationFn: () => projectsApi.createSourceBinding(projectId, {
      binding_id: FIXTURE_SOURCE_BINDING_ID,
      connector_id: FIXTURE_SOURCE_CONNECTOR_ID,
      source_type: FIXTURE_SOURCE_TYPE,
      external_ref: { feed_id: "fixture.default" },
      display_name: t("projectSettings.connectors.fixtureSourceDefaultName"),
      pack_ids: [FIXTURE_SOURCE_PACK_ID],
      entity_hint_config: {},
      enabled: true,
    }),
    onSuccess: refresh,
  });
  const toggleSourceBindingMutation = useMutation({
    mutationFn: (binding: SourceBindingRecord) => projectsApi.updateSourceBinding(
      projectId,
      binding.binding_id,
      { enabled: !binding.enabled },
    ),
    onSuccess: refresh,
  });

  const busy = installMutation.isPending
    || createLocalBindingMutation.isPending
    || createFixturePublishBindingMutation.isPending
    || toggleBindingMutation.isPending
    || createFixtureSourceBindingMutation.isPending
    || toggleSourceBindingMutation.isPending;
  const error = installMutation.error
    ?? createLocalBindingMutation.error
    ?? createFixturePublishBindingMutation.error
    ?? toggleBindingMutation.error
    ?? createFixtureSourceBindingMutation.error
    ?? toggleSourceBindingMutation.error;

  return (
    <Surface id={surfaceId} className="space-y-5 scroll-mt-24">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-3xl">
          <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("projectSettings.connectors.title")}</h3>
          <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
            {t("projectSettings.connectors.description")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Chip tone="info">{t("projectSettings.connectors.installedCount", { count: settings?.installations?.length ?? 0 })}</Chip>
          <Chip tone="neutral">{t("projectSettings.connectors.bindingCount", { count: settings?.target_bindings?.length ?? 0 })}</Chip>
          <Chip tone="neutral">{t("projectSettings.connectors.sourceBindingCount", { count: settings?.source_bindings?.length ?? 0 })}</Chip>
        </div>
      </div>

      {settingsQuery.isLoading ? (
        <p className="text-sm text-[var(--text-secondary)]">{t("projectSettings.connectors.loading")}</p>
      ) : settingsQuery.error ? (
        <p className="text-sm text-[var(--danger-primary)]">{t("projectSettings.connectors.failed")}</p>
      ) : settings ? (
        <>
          <div className="grid gap-3 lg:grid-cols-2">
            {settings.connectors?.map((connector) => (
              <ConnectorDescriptorCard
                key={connector.connector_id}
                connector={connector}
                installed={installedConnectorIds.has(connector.connector_id)}
                disabled={!isAdmin || busy}
                onInstall={() => installMutation.mutate(connector.connector_id)}
              />
            ))}
          </div>

          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-sm font-semibold text-[var(--text-primary)]">{t("projectSettings.connectors.bindingsTitle")}</p>
                <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
                  {t("projectSettings.connectors.bindingsDescription")}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {isAdmin && !localRecordBinding ? (
                  <Button type="button" disabled={busy} onClick={() => createLocalBindingMutation.mutate()}>
                    {t("projectSettings.connectors.createLocalRecordBinding")}
                  </Button>
                ) : null}
                {isAdmin && installedConnectorIds.has(FIXTURE_PUBLISH_CONNECTOR_ID) && !fixturePublishBinding ? (
                  <Button type="button" variant="secondary" disabled={busy} onClick={() => createFixturePublishBindingMutation.mutate()}>
                    {t("projectSettings.connectors.createFixturePublishBinding")}
                  </Button>
                ) : null}
              </div>
            </div>
            {(settings.target_bindings ?? []).length > 0 ? (
              <div className="mt-3 space-y-2">
                {settings.target_bindings?.map((binding) => (
                  <div key={binding.binding_id} className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-[var(--text-primary)]">{binding.display_name}</p>
                        <p className="mt-1 text-xs leading-5 text-[var(--text-tertiary)] [overflow-wrap:anywhere]">
                          {binding.connector_id} / {binding.capability_id} / {binding.binding_id}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Chip tone={binding.enabled ? "success" : "neutral"}>
                          {binding.enabled ? t("projectSettings.connectors.enabled") : t("projectSettings.connectors.disabled")}
                        </Chip>
                        {isAdmin ? (
                          <Button type="button" variant="secondary" disabled={busy} onClick={() => toggleBindingMutation.mutate(binding)}>
                            {binding.enabled ? t("projectSettings.connectors.disable") : t("projectSettings.connectors.enable")}
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState
                title={t("projectSettings.connectors.noBindingsTitle")}
                description={t("projectSettings.connectors.noBindingsDescription")}
              />
            )}
          </div>

          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-sm font-semibold text-[var(--text-primary)]">{t("projectSettings.connectors.sourceBindingsTitle")}</p>
                <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
                  {t("projectSettings.connectors.sourceBindingsDescription")}
                </p>
              </div>
              {isAdmin && !fixtureSourceBinding ? (
                <Button type="button" disabled={busy} onClick={() => createFixtureSourceBindingMutation.mutate()}>
                  {t("projectSettings.connectors.createFixtureSourceBinding")}
                </Button>
              ) : null}
            </div>
            {(settings.source_bindings ?? []).length > 0 ? (
              <div className="mt-3 space-y-2">
                {settings.source_bindings?.map((binding) => (
                  <SourceBindingCard
                    key={binding.binding_id}
                    binding={binding}
                    disabled={busy}
                    canToggle={isAdmin}
                    onToggle={() => toggleSourceBindingMutation.mutate(binding)}
                  />
                ))}
              </div>
            ) : (
              <EmptyState
                title={t("projectSettings.connectors.noSourceBindingsTitle")}
                description={t("projectSettings.connectors.noSourceBindingsDescription")}
              />
            )}
          </div>

          <ul className="space-y-1 text-sm leading-6 text-[var(--text-secondary)]">
            {(settings.boundary_notes ?? []).map((note) => <li key={note}>- {note}</li>)}
          </ul>
          {error ? <p className="text-sm text-[var(--danger-primary)]">{error instanceof Error ? error.message : t("projectSettings.connectors.saveFailed")}</p> : null}
        </>
      ) : null}
    </Surface>
  );
}

function SourceBindingCard({
  binding,
  disabled,
  canToggle,
  onToggle,
}: {
  binding: SourceBindingRecord;
  disabled: boolean;
  canToggle: boolean;
  onToggle: () => void;
}) {
  const { t } = useDashboardLanguage();
  const packList = (binding.pack_ids ?? []).join(", ") || t("projectSettings.connectors.noSourcePacks");
  return (
    <div className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-[var(--text-primary)]">{binding.display_name}</p>
          <p className="mt-1 text-xs leading-5 text-[var(--text-tertiary)] [overflow-wrap:anywhere]">
            {binding.connector_id} / {binding.source_type} / {binding.binding_id}
          </p>
          <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)] [overflow-wrap:anywhere]">
            {t("projectSettings.connectors.sourcePacks", { packs: packList })}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone={binding.enabled ? "success" : "neutral"}>
            {binding.enabled ? t("projectSettings.connectors.enabled") : t("projectSettings.connectors.disabled")}
          </Chip>
          {canToggle ? (
            <Button type="button" variant="secondary" disabled={disabled} onClick={onToggle}>
              {binding.enabled ? t("projectSettings.connectors.disable") : t("projectSettings.connectors.enable")}
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function ConnectorDescriptorCard({
  connector,
  installed,
  disabled,
  onInstall,
}: {
  connector: ConnectorDescriptorRecord;
  installed: boolean;
  disabled: boolean;
  onInstall: () => void;
}) {
  const { t } = useDashboardLanguage();
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-[var(--text-primary)]">{connector.display_name}</p>
          <p className="mt-1 text-xs text-[var(--text-tertiary)] [overflow-wrap:anywhere]">{connector.connector_id}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Chip tone={connector.external_write ? "warning" : "neutral"}>
            {connector.external_write ? t("projectSettings.connectors.externalWrite") : t("projectSettings.connectors.localOnly")}
          </Chip>
          <Chip tone={installed ? "success" : "neutral"}>
            {installed ? t("projectSettings.connectors.installed") : t("projectSettings.connectors.available")}
          </Chip>
        </div>
      </div>
      <p className="mt-3 text-sm leading-6 text-[var(--text-secondary)]">
        {t("projectSettings.connectors.capabilities", { count: connector.capabilities?.length ?? 0 })}: {(connector.capabilities ?? []).join(", ") || "-"}
      </p>
      {!installed ? (
        <Button type="button" className="mt-3" variant="secondary" disabled={disabled} onClick={onInstall}>
          {t("projectSettings.connectors.install")}
        </Button>
      ) : null}
    </div>
  );
}
