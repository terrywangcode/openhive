"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { adminApi, ApiError, extensionsApi } from "@/lib/api";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import {
  describeExtensionSourceType,
  describeExtensionTrustTier,
  describeExtensionType,
} from "@/lib/extensions-hub";
import type {
  AuthorizedUser,
  ExtensionCatalogRecord,
  InstalledExtensionRecord,
  ProjectDetail,
  ProjectExtensionAuthorizationRecord,
  ProjectExtensionAuthorizationRights,
} from "@/types/api";

type RightsKey = keyof Required<ProjectExtensionAuthorizationRights>;
type RightsDraft = Record<RightsKey, boolean>;
type RightsDraftState = {
  key: string;
  rights: RightsDraft;
};

const RIGHT_KEYS = [
  "can_assign",
  "can_edit_local_copy",
  "can_pin_version",
  "can_upgrade_version",
  "can_override_source",
  "can_promote_shared",
] as const satisfies readonly RightsKey[];

const DEFAULT_RIGHTS: RightsDraft = {
  can_assign: true,
  can_edit_local_copy: true,
  can_pin_version: true,
  can_upgrade_version: true,
  can_override_source: false,
  can_promote_shared: false,
};

const CHECKBOX_CLASS =
  "mt-0.5 h-4 w-4 rounded border border-[var(--border-strong)] bg-[var(--surface-panel)] text-[var(--text-primary)]";

export function ProjectExtensionAuthorizationSection({
  projectId,
  project,
}: {
  projectId: string;
  project: ProjectDetail;
}) {
  const queryClient = useQueryClient();
  const { language, t } = useDashboardLanguage();
  const [selectedExtensionId, setSelectedExtensionId] = useState("");
  const [selectedOperatorId, setSelectedOperatorId] = useState(project.pm_user_id);
  const [rightsDraftState, setRightsDraftState] = useState<RightsDraftState>({
    key: "",
    rights: DEFAULT_RIGHTS,
  });
  const [notice, setNotice] = useState<string | null>(null);

  const catalogQuery = useQuery({
    queryKey: ["extensions", "catalog"],
    queryFn: () => extensionsApi.listCatalog(),
  });
  const installedQuery = useQuery({
    queryKey: ["extensions", "installed"],
    queryFn: () => extensionsApi.listInstalled(),
  });
  const authorizationsQuery = useQuery({
    queryKey: ["project-extension-authorizations", projectId],
    queryFn: () => extensionsApi.listProjectAuthorizations(projectId),
  });
  const usersQuery = useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => adminApi.listUsers(),
  });

  const catalogItems = useMemo(
    () => [...(catalogQuery.data?.items ?? [])].sort((a, b) => a.display_name.localeCompare(b.display_name)),
    [catalogQuery.data?.items],
  );
  const installedById = useMemo(
    () => new Map((installedQuery.data?.items ?? []).map((item) => [item.extension_id, item])),
    [installedQuery.data?.items],
  );
  const authorizations = useMemo(
    () => [...(authorizationsQuery.data?.items ?? [])].sort(sortAuthorizations),
    [authorizationsQuery.data?.items],
  );

  const effectiveSelectedExtensionId = selectedExtensionId || catalogItems[0]?.extension_id || "";

  const selectedAuthorization = authorizations.find((authorization) => (
    authorization.extension_id === effectiveSelectedExtensionId
    && (authorization.operator_user_id ?? "") === selectedOperatorId
  )) ?? null;

  const pmUsers = useMemo(
    () => buildPmUserOptions(usersQuery.data ?? [], project.pm_user_id),
    [project.pm_user_id, usersQuery.data],
  );

  const draftKey = `${effectiveSelectedExtensionId}:${selectedOperatorId}`;
  const rightsDraft = rightsDraftState.key === draftKey
    ? rightsDraftState.rights
    : normalizeRights(selectedAuthorization?.rights);
  const selectedCatalog = catalogItems.find((item) => item.extension_id === effectiveSelectedExtensionId) ?? null;
  const selectedInstalled = effectiveSelectedExtensionId ? installedById.get(effectiveSelectedExtensionId) ?? null : null;
  const grantIsDirty = selectedAuthorization
    ? !rightsEqual(rightsDraft, normalizeRights(selectedAuthorization.rights))
    : true;
  const queriesPending = catalogQuery.isPending || installedQuery.isPending || authorizationsQuery.isPending || usersQuery.isPending;
  const loadError = catalogQuery.error ?? installedQuery.error ?? authorizationsQuery.error ?? usersQuery.error;

  const saveMutation = useMutation({
    mutationFn: () => extensionsApi.updateProjectAuthorization(projectId, effectiveSelectedExtensionId, {
      operator_user_id: selectedOperatorId || null,
      rights: rightsDraft,
    }),
    onSuccess: async () => {
      setNotice(selectedAuthorization
        ? t("projectSettings.extensionGrants.notice.updated")
        : t("projectSettings.extensionGrants.notice.created"));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["project-extension-authorizations", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["project-authorized-extensions", projectId] }),
      ]);
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (authorization: ProjectExtensionAuthorizationRecord) =>
      extensionsApi.deleteProjectAuthorization(
        projectId,
        authorization.extension_id,
        authorization.operator_user_id ?? null,
      ),
    onSuccess: async () => {
      setNotice(t("projectSettings.extensionGrants.notice.revoked"));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["project-extension-authorizations", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["project-authorized-extensions", projectId] }),
      ]);
    },
  });

  return (
    <Surface id="project-extension-grants" className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSettings.extensionGrants.title")}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t("projectSettings.extensionGrants.description")}
          </p>
        </div>
        <ActionLink href="/extensions" variant="subtle" className="px-3">
          {t("projectSettings.extensionGrants.openHub")}
        </ActionLink>
      </div>

      {notice ? (
        <div className="rounded-[1rem] border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      ) : null}
      <ErrorBanner error={loadError ?? saveMutation.error ?? revokeMutation.error} fallback={t("projectSettings.extensionGrants.failed")} />

      {queriesPending ? (
        <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3 text-sm text-[var(--text-secondary)]">
          {t("projectSettings.extensionGrants.loading")}
        </div>
      ) : catalogItems.length === 0 ? (
        <EmptyState
          title={t("projectSettings.extensionGrants.emptyCatalogTitle")}
          description={t("projectSettings.extensionGrants.emptyCatalogDescription")}
        />
      ) : (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,0.92fr)_minmax(0,1.08fr)]">
          <div className="space-y-4 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
            <div>
              <h3 className="text-base font-semibold text-[var(--text-primary)]">
                {selectedAuthorization
                  ? t("projectSettings.extensionGrants.form.updateTitle")
                  : t("projectSettings.extensionGrants.form.createTitle")}
              </h3>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("projectSettings.extensionGrants.form.description")}
              </p>
            </div>

            <div className="grid gap-3 md:grid-cols-2">
              <SelectField
                label={t("projectSettings.extensionGrants.extension")}
                value={effectiveSelectedExtensionId}
                onChange={(event) => {
                  setSelectedExtensionId(event.target.value);
                  setNotice(null);
                }}
                options={catalogItems.map((item) => ({
                  value: item.extension_id,
                  label: `${item.display_name} (${item.extension_id})`,
                }))}
              />
              <SelectField
                label={t("projectSettings.extensionGrants.operator")}
                value={selectedOperatorId}
                onChange={(event) => {
                  setSelectedOperatorId(event.target.value);
                  setNotice(null);
                }}
                options={[
                  { value: "", label: t("projectSettings.extensionGrants.operator.projectWide") },
                  ...pmUsers.map((user) => ({
                    value: user.username,
                    label: formatPmUserLabel(user, project.pm_user_id, t),
                  })),
                ]}
                helperText={t("projectSettings.extensionGrants.operator.helper")}
              />
            </div>

            {selectedCatalog ? (
              <SelectedExtensionSummary
                catalog={selectedCatalog}
                installed={selectedInstalled}
                language={language}
              />
            ) : null}

            <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
              <h4 className="text-sm font-semibold text-[var(--text-primary)]">
                {t("projectSettings.extensionGrants.rightsTitle")}
              </h4>
              <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                {t("projectSettings.extensionGrants.rightsDescription")}
              </p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {RIGHT_KEYS.map((key) => (
                  <label
                    key={key}
                    className="flex items-start gap-3 rounded-[0.85rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3"
                  >
                    <input
                      type="checkbox"
                      className={CHECKBOX_CLASS}
                      checked={rightsDraft[key]}
                      onChange={(event) => {
                        setRightsDraftState({
                          key: draftKey,
                          rights: { ...rightsDraft, [key]: event.target.checked },
                        });
                        setNotice(null);
                      }}
                    />
                    <span>
                      <span className="block text-sm font-medium text-[var(--text-primary)]">
                        {t(`projectSettings.extensionGrants.right.${key}` as const)}
                      </span>
                      <span className="mt-1 block text-xs leading-5 text-[var(--text-secondary)]">
                        {t(`projectSettings.extensionGrants.right.${key}.helper` as const)}
                      </span>
                    </span>
                  </label>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs leading-5 text-[var(--text-tertiary)]">
                {selectedOperatorId
                  ? t("projectSettings.extensionGrants.scope.pm", { operator: selectedOperatorId })
                  : t("projectSettings.extensionGrants.scope.project")}
              </p>
              <Button
                variant={grantIsDirty ? "primary" : "secondary"}
                disabled={!effectiveSelectedExtensionId || saveMutation.isPending || !grantIsDirty}
                onClick={() => {
                  setNotice(null);
                  saveMutation.mutate();
                }}
              >
                {saveMutation.isPending
                  ? t("projectSettings.extensionGrants.saving")
                  : selectedAuthorization
                    ? t("projectSettings.extensionGrants.update")
                    : t("projectSettings.extensionGrants.grant")}
              </Button>
            </div>
          </div>

          <div className="space-y-3">
            <div>
              <h3 className="text-base font-semibold text-[var(--text-primary)]">
                {t("projectSettings.extensionGrants.currentTitle")}
              </h3>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("projectSettings.extensionGrants.currentDescription")}
              </p>
            </div>

            {authorizations.length === 0 ? (
              <EmptyState
                title={t("projectSettings.extensionGrants.emptyTitle")}
                description={t("projectSettings.extensionGrants.emptyDescription")}
              />
            ) : (
              <div className="grid gap-3">
                {authorizations.map((authorization) => {
                  const catalog = catalogItems.find((item) => item.extension_id === authorization.extension_id) ?? null;
                  const installed = installedById.get(authorization.extension_id) ?? null;
                  return (
                    <AuthorizationCard
                      key={`${authorization.extension_id}:${authorization.operator_user_id ?? "project"}`}
                      authorization={authorization}
                      catalog={catalog}
                      installed={installed}
                      language={language}
                      active={
                        authorization.extension_id === effectiveSelectedExtensionId
                        && (authorization.operator_user_id ?? "") === selectedOperatorId
                      }
                      onEdit={() => {
                        setSelectedExtensionId(authorization.extension_id);
                        setSelectedOperatorId(authorization.operator_user_id ?? "");
                        setNotice(null);
                      }}
                      onRevoke={() => {
                        setNotice(null);
                        revokeMutation.mutate(authorization);
                      }}
                      revokePending={revokeMutation.isPending}
                    />
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </Surface>
  );
}

function SelectedExtensionSummary({
  catalog,
  installed,
  language,
}: {
  catalog: ExtensionCatalogRecord;
  installed: InstalledExtensionRecord | null;
  language: ReturnType<typeof useDashboardLanguage>["language"];
}) {
  const { t } = useDashboardLanguage();
  return (
    <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
      <div className="flex flex-wrap gap-2">
        <Chip tone="info">{describeExtensionType(catalog.extension_type, language)}</Chip>
        <Chip tone="neutral">{describeExtensionSourceType(catalog.source_type, language)}</Chip>
        <Chip tone="warning">{describeExtensionTrustTier(catalog.trust_tier, language)}</Chip>
        <Chip tone={installed?.enabled ? "success" : "warning"}>
          {installed?.enabled
            ? t("projectSettings.extensionGrants.installState.enabled")
            : installed
              ? t("projectSettings.extensionGrants.installState.disabled")
              : t("projectSettings.extensionGrants.installState.notInstalled")}
        </Chip>
      </div>
      <h4 className="mt-3 text-sm font-semibold text-[var(--text-primary)]">{catalog.display_name}</h4>
      <p className="mt-1 break-all font-mono text-xs text-[var(--text-secondary)]">{catalog.extension_id}</p>
      <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{catalog.description}</p>
    </div>
  );
}

function AuthorizationCard({
  authorization,
  catalog,
  installed,
  language,
  active,
  onEdit,
  onRevoke,
  revokePending,
}: {
  authorization: ProjectExtensionAuthorizationRecord;
  catalog: ExtensionCatalogRecord | null;
  installed: InstalledExtensionRecord | null;
  language: ReturnType<typeof useDashboardLanguage>["language"];
  active: boolean;
  onEdit: () => void;
  onRevoke: () => void;
  revokePending: boolean;
}) {
  const { t } = useDashboardLanguage();
  const rights = normalizeRights(authorization.rights);
  return (
    <div
      className={[
        "rounded-[1rem] border bg-[var(--surface-panel-muted)] p-4",
        active ? "border-[var(--border-strong)]" : "border-[var(--border-subtle)]",
      ].join(" ")}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h4 className="text-sm font-semibold text-[var(--text-primary)]">
            {catalog?.display_name ?? authorization.extension_id}
          </h4>
          <p className="mt-1 break-all font-mono text-xs text-[var(--text-secondary)]">
            {authorization.extension_id}
          </p>
        </div>
        <Chip tone={installed?.enabled ? "success" : "warning"}>
          {installed?.enabled
            ? t("projectSettings.extensionGrants.installState.enabled")
            : installed
              ? t("projectSettings.extensionGrants.installState.disabled")
              : t("projectSettings.extensionGrants.installState.notInstalled")}
        </Chip>
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        {catalog ? (
          <>
            <Chip tone="info">{describeExtensionType(catalog.extension_type, language)}</Chip>
            <Chip tone="neutral">{describeExtensionSourceType(catalog.source_type, language)}</Chip>
          </>
        ) : null}
        <Chip tone="neutral">
          {authorization.operator_user_id
            ? t("projectSettings.extensionGrants.card.pmScope", { operator: authorization.operator_user_id })
            : t("projectSettings.extensionGrants.card.projectScope")}
        </Chip>
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        {RIGHT_KEYS.filter((key) => rights[key]).map((key) => (
          <Chip key={key} tone={rightTone(key)}>
            {t(`projectSettings.extensionGrants.right.${key}` as const)}
          </Chip>
        ))}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-[var(--text-tertiary)]">
          {t("projectSettings.extensionGrants.card.updated", {
            by: authorization.updated_by,
            at: formatDashboardDateTime(language, authorization.updated_at),
          })}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={onEdit}>
            {t("projectSettings.extensionGrants.edit")}
          </Button>
          <Button size="sm" variant="danger" disabled={revokePending} onClick={onRevoke}>
            {t("projectSettings.extensionGrants.revoke")}
          </Button>
        </div>
      </div>
    </div>
  );
}

function normalizeRights(rights: ProjectExtensionAuthorizationRights | undefined): RightsDraft {
  return {
    can_assign: rights?.can_assign ?? DEFAULT_RIGHTS.can_assign,
    can_edit_local_copy: rights?.can_edit_local_copy ?? DEFAULT_RIGHTS.can_edit_local_copy,
    can_pin_version: rights?.can_pin_version ?? DEFAULT_RIGHTS.can_pin_version,
    can_upgrade_version: rights?.can_upgrade_version ?? DEFAULT_RIGHTS.can_upgrade_version,
    can_override_source: rights?.can_override_source ?? DEFAULT_RIGHTS.can_override_source,
    can_promote_shared: rights?.can_promote_shared ?? DEFAULT_RIGHTS.can_promote_shared,
  };
}

function rightsEqual(left: RightsDraft, right: RightsDraft): boolean {
  return RIGHT_KEYS.every((key) => left[key] === right[key]);
}

function sortAuthorizations(
  left: ProjectExtensionAuthorizationRecord,
  right: ProjectExtensionAuthorizationRecord,
): number {
  return left.extension_id.localeCompare(right.extension_id)
    || (left.operator_user_id ?? "").localeCompare(right.operator_user_id ?? "");
}

function buildPmUserOptions(users: AuthorizedUser[], projectPmUserId: string): AuthorizedUser[] {
  const byUsername = new Map<string, AuthorizedUser>();
  for (const user of users) {
    if (user.role === "pm") {
      byUsername.set(user.username, user);
    }
  }
  if (!byUsername.has(projectPmUserId)) {
    byUsername.set(projectPmUserId, {
      username: projectPmUserId,
      name: projectPmUserId,
      role: "pm",
      status: "active",
      activation_expires_at: null,
      feishu_user_id: null,
      invited_by: null,
      created_at: "",
    });
  }
  return [...byUsername.values()].sort((a, b) => a.username.localeCompare(b.username));
}

function formatPmUserLabel(
  user: AuthorizedUser,
  projectPmUserId: string,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  const base = user.name && user.name !== user.username
    ? `${user.name} (${user.username})`
    : user.username;
  return user.username === projectPmUserId
    ? `${base} - ${t("projectSettings.extensionGrants.operator.projectPm")}`
    : base;
}

function rightTone(key: RightsKey): "success" | "neutral" | "warning" {
  if (key === "can_assign" || key === "can_edit_local_copy") {
    return "success";
  }
  if (key === "can_override_source" || key === "can_promote_shared") {
    return "warning";
  }
  return "neutral";
}

function getErrorMessage(error: unknown, fallback: string) {
  if (error instanceof ApiError) {
    return error.message;
  }
  if (error instanceof Error && error.message.trim().length > 0) {
    return error.message;
  }
  return fallback;
}

function ErrorBanner({
  error,
  fallback,
}: {
  error: unknown;
  fallback: string;
}) {
  if (!error) {
    return null;
  }
  return (
    <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
      {getErrorMessage(error, fallback)}
    </div>
  );
}
