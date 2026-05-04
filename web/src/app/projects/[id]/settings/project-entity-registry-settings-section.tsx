"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { Surface } from "@/components/ui/surface";
import { TextField } from "@/components/ui/text-field";
import { projectsApi } from "@/lib/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ProjectEntityRecord } from "@/types/api";

type EntityDraft = {
  entityType: string;
  entityKey: string;
  displayName: string;
  alias: string;
};

const EMPTY_DRAFT: EntityDraft = {
  entityType: "",
  entityKey: "",
  displayName: "",
  alias: "",
};

export function ProjectEntityRegistrySettingsSection({
  projectId,
  surfaceId = "project-entities",
}: {
  projectId: string;
  surfaceId?: string | undefined;
}) {
  const { t } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<EntityDraft>(EMPTY_DRAFT);
  const entitiesQuery = useQuery({
    queryKey: ["project-entities", projectId],
    queryFn: () => projectsApi.listEntities(projectId),
  });
  const entities = entitiesQuery.data?.items ?? [];

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["project-entities", projectId] });
  };

  const createMutation = useMutation({
    mutationFn: async (request: EntityDraft) => {
      const entity = await projectsApi.createEntity(projectId, {
        entity_type: request.entityType.trim(),
        entity_key: request.entityKey.trim(),
        display_name: request.displayName.trim(),
        attributes: {},
        status: "active",
      });
      const alias = request.alias.trim();
      if (alias) {
        await projectsApi.createEntityAlias(projectId, entity.entity_id, {
          alias,
          source: "dashboard",
        });
      }
      return entity;
    },
    onSuccess: async () => {
      setDraft(EMPTY_DRAFT);
      await refresh();
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (entity: ProjectEntityRecord) => projectsApi.updateEntity(
      projectId,
      entity.entity_id,
      { status: entity.status === "active" ? "inactive" : "active" },
    ),
    onSuccess: refresh,
  });

  const submitCreate = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!draft.entityType.trim() || !draft.entityKey.trim() || !draft.displayName.trim()) {
      return;
    }
    createMutation.mutate(draft);
  };

  const busy = createMutation.isPending || toggleMutation.isPending;
  const error = createMutation.error ?? toggleMutation.error;

  return (
    <Surface id={surfaceId} className="space-y-5 scroll-mt-24">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-3xl">
          <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("projectSettings.entities.title")}</h3>
          <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{t("projectSettings.entities.description")}</p>
        </div>
        <Chip tone="info">{t("projectSettings.entities.count", { count: entities.length })}</Chip>
      </div>

      <form className="grid gap-3 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4 lg:grid-cols-4" onSubmit={submitCreate}>
        <TextField
          label={t("projectSettings.entities.typeLabel")}
          value={draft.entityType}
          placeholder="brand"
          onChange={(event) => setDraft((current) => ({ ...current, entityType: event.target.value }))}
        />
        <TextField
          label={t("projectSettings.entities.keyLabel")}
          value={draft.entityKey}
          placeholder="own"
          onChange={(event) => setDraft((current) => ({ ...current, entityKey: event.target.value }))}
        />
        <TextField
          label={t("projectSettings.entities.nameLabel")}
          value={draft.displayName}
          placeholder={t("projectSettings.entities.namePlaceholder")}
          onChange={(event) => setDraft((current) => ({ ...current, displayName: event.target.value }))}
        />
        <TextField
          label={t("projectSettings.entities.aliasLabel")}
          value={draft.alias}
          placeholder={t("projectSettings.entities.aliasPlaceholder")}
          onChange={(event) => setDraft((current) => ({ ...current, alias: event.target.value }))}
        />
        <div className="lg:col-span-4">
          <Button type="submit" disabled={busy || !draft.entityType.trim() || !draft.entityKey.trim() || !draft.displayName.trim()}>
            {createMutation.isPending ? t("projectSettings.entities.saving") : t("projectSettings.entities.create")}
          </Button>
        </div>
      </form>

      {entitiesQuery.isLoading ? (
        <p className="text-sm text-[var(--text-secondary)]">{t("projectSettings.entities.loading")}</p>
      ) : entitiesQuery.error ? (
        <p className="text-sm text-[var(--danger-primary)]">{t("projectSettings.entities.failed")}</p>
      ) : entities.length > 0 ? (
        <div className="space-y-2">
          {entities.map((entity) => (
            <div key={entity.entity_id} className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-[var(--text-primary)]">{entity.display_name}</p>
                  <p className="mt-1 text-xs leading-5 text-[var(--text-tertiary)] [overflow-wrap:anywhere]">
                    {entity.entity_type} / {entity.entity_key} / {entity.entity_id}
                  </p>
                  <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
                    {(entity.aliases ?? []).map((alias) => alias.alias).join(", ") || t("projectSettings.entities.noAliases")}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Chip tone={entity.status === "active" ? "success" : "neutral"}>{entity.status}</Chip>
                  <Button type="button" variant="secondary" disabled={busy} onClick={() => toggleMutation.mutate(entity)}>
                    {entity.status === "active" ? t("projectSettings.entities.deactivate") : t("projectSettings.entities.activate")}
                  </Button>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <EmptyState
          title={t("projectSettings.entities.emptyTitle")}
          description={t("projectSettings.entities.emptyDescription")}
        />
      )}

      {error ? (
        <p className="text-sm text-[var(--danger-primary)]">
          {error instanceof Error ? error.message : t("projectSettings.entities.saveFailed")}
        </p>
      ) : null}
      <p className="text-xs leading-5 text-[var(--text-tertiary)]">{t("projectSettings.entities.secretBoundary")}</p>
    </Surface>
  );
}
