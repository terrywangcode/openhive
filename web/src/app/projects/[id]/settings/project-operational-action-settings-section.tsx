"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { CheckboxCard } from "@/components/ui/checkbox-card";
import { Chip } from "@/components/ui/chip";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { projectsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ProjectOperationalActionSettingsUpdateRequest } from "@/types/api";

export function ProjectOperationalActionSettingsSection({
  projectId,
  surfaceId = "project-operational-actions",
}: {
  projectId: string;
  surfaceId?: string | undefined;
}) {
  const { user } = useAuth();
  const { t } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const isAdmin = user?.role === "admin";
  const [enabledDraft, setEnabledDraft] = useState<string[] | null>(null);
  const [requiredRoleDraft, setRequiredRoleDraft] = useState<"pm" | "admin" | null>(null);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);

  const settingsQuery = useQuery({
    queryKey: ["project-operational-action-settings", projectId],
    queryFn: () => projectsApi.getOperationalActionSettings(projectId),
  });

  const settings = settingsQuery.data;
  const enabledPackIds = enabledDraft ?? (settings?.packs ?? []).filter((pack) => pack.enabled).map((pack) => pack.pack_id);
  const requiredRole = requiredRoleDraft ?? settings?.policy?.required_role ?? "pm";
  const connectorMode = settings?.policy?.connector_mode ?? "local_record_only";
  const externalWritebackEnabled = connectorMode === "target_binding" && settings?.policy?.external_writeback_enabled === true;
  const connectorModeLabel = connectorMode === "target_binding"
    ? t("projectSettings.operationalActions.connectorMode.targetBinding")
    : t("projectSettings.operationalActions.connectorMode.localRecordOnly");
  const writebackLabel = externalWritebackEnabled
    ? t("projectSettings.operationalActions.externalWriteback.enabled")
    : t("projectSettings.operationalActions.externalWriteback.disabled");
  const isDirty = Boolean(settings)
    && (JSON.stringify([...enabledPackIds].sort()) !== JSON.stringify((settings?.packs ?? []).filter((pack) => pack.enabled).map((pack) => pack.pack_id).sort())
      || requiredRole !== settings?.policy?.required_role);

  const updateMutation = useMutation({
    mutationFn: (request: ProjectOperationalActionSettingsUpdateRequest) =>
      projectsApi.updateOperationalActionSettings(projectId, request),
    onSuccess: async () => {
      setEnabledDraft(null);
      setRequiredRoleDraft(null);
      setSaveNotice(t("projectSettings.operationalActions.saved"));
      await queryClient.invalidateQueries({ queryKey: ["project-operational-action-settings", projectId] });
    },
    onError: (error) => {
      setSaveNotice(error instanceof Error ? error.message : t("projectSettings.operationalActions.saveFailed"));
    },
  });

  const packs = settings?.packs ?? [];
  const enabledCount = enabledPackIds.length;
  const boundaryNotes = settings?.boundary_notes ?? [];
  const roleOptions = useMemo(() => [
    { value: "pm", label: t("projectSettings.operationalActions.requiredRole.pm") },
    { value: "admin", label: t("projectSettings.operationalActions.requiredRole.admin") },
  ], [t]);

  const togglePack = (packId: string) => {
    setSaveNotice(null);
    const current = new Set(enabledPackIds);
    if (current.has(packId)) {
      current.delete(packId);
    } else {
      current.add(packId);
    }
    setEnabledDraft([...current].sort());
  };

  return (
    <Surface id={surfaceId} className="space-y-5 scroll-mt-24">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-3xl">
          <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("projectSettings.operationalActions.title")}</h3>
          <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
            {t("projectSettings.operationalActions.description")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Chip tone="info">{t("projectSettings.operationalActions.enabledCount", { count: enabledCount })}</Chip>
          <Chip tone={connectorMode === "target_binding" ? "accent" : "neutral"}>{connectorModeLabel}</Chip>
          <Chip tone={externalWritebackEnabled ? "warning" : "neutral"}>{writebackLabel}</Chip>
        </div>
      </div>

      {settingsQuery.isLoading ? (
        <p className="text-sm text-[var(--text-secondary)]">{t("projectSettings.operationalActions.loading")}</p>
      ) : settingsQuery.error ? (
        <p className="text-sm text-[var(--danger-primary)]">{t("projectSettings.operationalActions.failed")}</p>
      ) : (
        <>
          <div className="grid gap-3 lg:grid-cols-2">
            {packs.map((pack) => (
              <CheckboxCard
                key={pack.pack_id}
                checked={enabledPackIds.includes(pack.pack_id)}
                disabled={!isAdmin || updateMutation.isPending}
                onChange={() => togglePack(pack.pack_id)}
              >
                <span className="block text-sm font-semibold text-[var(--text-primary)]">{pack.display_name}</span>
                <span className="mt-1 block text-sm leading-6 text-[var(--text-secondary)]">
                  {t("projectSettings.operationalActions.packSummary", {
                    rules: pack.rule_count,
                    samples: pack.sample_signal_count,
                  })}
                </span>
                <span className="mt-2 block text-xs font-medium uppercase tracking-[0.08em] text-[var(--text-tertiary)]">
                  {t("projectSettings.operationalActions.packLifecycle", {
                    state: pack.installed
                      ? t("projectSettings.operationalActions.packInstalled")
                      : t("projectSettings.operationalActions.packCatalog"),
                    source: pack.source ?? "builtin",
                    version: pack.version ?? "catalog",
                  })}
                </span>
              </CheckboxCard>
            ))}
          </div>

          <div className="grid gap-4 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
            <SelectField
              label={t("projectSettings.operationalActions.requiredRole")}
              value={requiredRole}
              disabled={!isAdmin || updateMutation.isPending}
              options={roleOptions}
              helperText={t("projectSettings.operationalActions.requiredRoleHelper")}
              onChange={(event) => {
                setSaveNotice(null);
                setRequiredRoleDraft(event.target.value === "admin" ? "admin" : "pm");
              }}
            />
            <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
              <p className="text-sm font-semibold text-[var(--text-primary)]">{t("projectSettings.operationalActions.boundaryTitle")}</p>
              <ul className="mt-2 space-y-1 text-sm leading-6 text-[var(--text-secondary)]">
                {boundaryNotes.map((note) => <li key={note}>- {note}</li>)}
              </ul>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-[var(--text-secondary)]">
              {saveNotice ?? (isAdmin ? t("projectSettings.operationalActions.auditHelper") : t("projectSettings.operationalActions.readOnlyHelper"))}
            </p>
            {isAdmin ? (
              <Button
                type="button"
                disabled={!isDirty || updateMutation.isPending}
                onClick={() => updateMutation.mutate({
                  enabled_pack_ids: enabledPackIds,
                  approval_required: true,
                  required_role: requiredRole,
                })}
              >
                {updateMutation.isPending ? t("projectSettings.operationalActions.saving") : t("projectSettings.operationalActions.save")}
              </Button>
            ) : null}
          </div>
        </>
      )}
    </Surface>
  );
}
