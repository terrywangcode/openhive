"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { ApiError, extensionsApi, projectsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { useE2eMocks } from "@/lib/e2e-mocks";
import {
  describeExtensionSourceType,
  describeExtensionTrustTier,
  describeExtensionType,
} from "@/lib/extensions-hub";
import type {
  AuthorizedProjectExtensionItem,
  PlatformExtensionEntitlementRights,
  ProjectDetail,
  ProjectExtensionAssignment,
  ProjectInstalledSkillContentInfo,
} from "@/types/api";

type SkillTargetOption = {
  agentId: string;
  role: "keeper" | "scout";
  groupId: string | null;
  label: string;
  subtitle: string;
};

type EditorSelection = {
  extensionId: string;
  extensionLabel: string;
  skillName: string;
  targetAgentId: string;
  localPath: string | null;
};

type EditorDraft = {
  key: string;
  skillMarkdown: string;
  scriptContent: string;
};

type PendingVersionConflict = {
  extensionId: string;
  message: string;
  targetVersion: string;
};

const EDITOR_TEXTAREA_CLASS =
  "min-h-[12rem] w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3.5 py-3 font-mono text-xs leading-6 text-[var(--text-primary)] transition outline-none hover:border-[var(--border-strong)] focus:border-[var(--border-strong)] focus:bg-[#fbfbf9] focus:shadow-[0_0_0_3px_rgba(17,23,20,0.04)]";

export function ProjectExtensionOperationsSection({
  projectId,
  project,
}: {
  projectId: string;
  project: ProjectDetail;
}) {
  const queryClient = useQueryClient();
  const { language, t } = useDashboardLanguage();
  const { user } = useAuth();
  const e2eMocks = useE2eMocks();
  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : user;
  const currentUserKey = effectiveUser?.username ?? "anonymous";
  const [selectedTargetAgentId, setSelectedTargetAgentId] = useState<string>(
    project.agents.find((agent) => agent.agent_type === "keeper")?.agent_id
      ?? project.scouts[0]?.agent_id
      ?? `keeper:${project.project_id}`,
  );
  const [editorSelection, setEditorSelection] = useState<EditorSelection | null>(null);
  const [editorDraft, setEditorDraft] = useState<EditorDraft>({
    key: "",
    skillMarkdown: "",
    scriptContent: "",
  });
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingVersionConflict, setPendingVersionConflict] = useState<PendingVersionConflict | null>(null);

  const usableQuery = useQuery({
    queryKey: ["project-usable-extensions", projectId, currentUserKey],
    queryFn: () => extensionsApi.listProjectUsable(projectId),
    staleTime: 0,
  });

  const targetOptions = useMemo<SkillTargetOption[]>(
    () => {
      const keeperAgentId = project.agents.find((agent) => agent.agent_type === "keeper")?.agent_id ?? `keeper:${project.project_id}`;
      const options: SkillTargetOption[] = [
        {
          agentId: keeperAgentId,
          role: "keeper",
          groupId: null,
          label: t("projectSettings.extensions.target.keeper"),
          subtitle: t("projectSettings.extensions.target.keeperDescription"),
        },
      ];
      for (const scout of project.scouts) {
        options.push({
          agentId: scout.agent_id,
          role: "scout",
          groupId: scout.group_id,
          label: scout.group_name,
          subtitle: t("projectSettings.extensions.target.scoutDescription", { groupId: scout.group_id }),
        });
      }
      return options;
    },
    [project, t],
  );

  const selectedTarget = targetOptions.find((target) => target.agentId === selectedTargetAgentId) ?? targetOptions[0] ?? null;
  const selectedTargetAssignments = useMemo(() => {
    if (!selectedTarget) {
      return [];
    }
    if (selectedTarget.role === "keeper") {
      return project.keeper_skill_assignments ?? [];
    }
    return project.scouts.find((scout) => scout.agent_id === selectedTarget.agentId)?.installed_skill_assignments ?? [];
  }, [project, selectedTarget]);

  const usableItems = useMemo(
    () => (usableQuery.data?.items ?? []).map((item) => {
      const derivedAssignments = selectedTargetAssignments.filter((assignment) => (
        (assignment.managed_by_extensions ?? []).includes(item.catalog.extension_id)
      ));
      const targetAssignment = (item.assignments ?? []).find((assignment) => assignmentMatchesTarget(assignment, selectedTarget)) ?? null;
      const assignedToSelectedTarget = targetAssignment !== null;
      return {
        ...item,
        derivedAssignments,
        assignedToSelectedTarget,
        targetAssignment,
      };
    }),
    [usableQuery.data?.items, selectedTarget, selectedTargetAssignments],
  );

  const contentQuery = useQuery({
    queryKey: ["project-usable-extension-editor", projectId, editorSelection?.targetAgentId ?? "", editorSelection?.skillName ?? ""],
    queryFn: () => projectsApi.getInstalledSkillContent(
      projectId,
      editorSelection?.skillName ?? "",
      editorSelection?.targetAgentId ?? "",
    ),
    enabled: Boolean(editorSelection?.skillName && editorSelection?.targetAgentId),
  });

  const assignMutation = useMutation({
    mutationFn: (item: AuthorizedProjectExtensionItem) => extensionsApi.assign({
      project_id: projectId,
      extension_id: item.catalog.extension_id,
      version: item.installed?.version ?? item.catalog.version,
      assignment_type: selectedTarget?.role === "scout" ? "agent" : "project",
      ...(selectedTarget?.role === "scout" ? { agent_id: selectedTarget.agentId } : {}),
    }),
    onSuccess: async () => {
      setNotice(t("projectSettings.extensions.notice.assignSuccess"));
      setPendingVersionConflict(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["project", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["project-usable-extensions", projectId] }),
      ]);
    },
  });

  const unassignMutation = useMutation({
    mutationFn: (item: AuthorizedProjectExtensionItem) => extensionsApi.unassign({
      project_id: projectId,
      extension_id: item.catalog.extension_id,
      assignment_type: selectedTarget?.role === "scout" ? "agent" : "project",
      ...(selectedTarget?.role === "scout" ? { agent_id: selectedTarget.agentId } : {}),
    }),
    onSuccess: async () => {
      setNotice(t("projectSettings.extensions.notice.unassignSuccess"));
      setEditorSelection(null);
      setPendingVersionConflict(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["project", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["project-usable-extensions", projectId] }),
      ]);
    },
  });

  const updateVersionMutation = useMutation({
    mutationFn: (payload: {
      item: AuthorizedProjectExtensionItem;
      conflictAction?: "cancel" | "overwrite";
    }) => extensionsApi.updateAssignmentVersion({
      project_id: projectId,
      extension_id: payload.item.catalog.extension_id,
      target_version: payload.item.installed?.version ?? payload.item.catalog.version,
      assignment_type: selectedTarget?.role === "scout" ? "agent" : "project",
      ...(selectedTarget?.role === "scout" ? { agent_id: selectedTarget.agentId } : {}),
      ...(payload.conflictAction ? { conflict_action: payload.conflictAction } : {}),
    }),
    onSuccess: async (data) => {
      if (data.status === "conflict") {
        setNotice(null);
        setPendingVersionConflict({
          extensionId: data.extension_id,
          message: data.message,
          targetVersion: data.installed_version,
        });
        return;
      }
      setPendingVersionConflict(null);
      setNotice(
        data.status === "already_at_version"
          ? t("projectSettings.extensions.notice.versionAlreadyPinned")
          : t("projectSettings.extensions.notice.versionUpdated"),
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["project", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["project-usable-extensions", projectId] }),
      ]);
    },
  });

  const updateEditorMutation = useMutation({
    mutationFn: (payload: {
      targetAgentId: string;
      skillName: string;
      skillMarkdown: string;
      scriptContent: string;
    }) => projectsApi.updateInstalledSkillContent(projectId, payload.skillName, {
      target_agent_id: payload.targetAgentId,
      skill_markdown: payload.skillMarkdown,
      script_content: payload.scriptContent,
    }),
    onSuccess: async (data) => {
      setNotice(t("projectSettings.extensions.notice.editorSaved"));
      setPendingVersionConflict(null);
      setEditorDraft({
        key: buildEditorKey(data),
        skillMarkdown: data.skill_markdown,
        scriptContent: data.script_content,
      });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["project", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["project-usable-extensions", projectId] }),
        queryClient.invalidateQueries({
          queryKey: ["project-usable-extension-editor", projectId, data.target_agent_id, data.skill_name],
        }),
      ]);
    },
  });

  const activeEditorDraft = contentQuery.data && editorDraft.key === buildEditorKey(contentQuery.data)
    ? editorDraft
    : {
        key: contentQuery.data ? buildEditorKey(contentQuery.data) : "",
        skillMarkdown: contentQuery.data?.skill_markdown ?? "",
        scriptContent: contentQuery.data?.script_content ?? "",
      };
  const editorDirty = contentQuery.data
    ? activeEditorDraft.skillMarkdown !== contentQuery.data.skill_markdown
      || activeEditorDraft.scriptContent !== contentQuery.data.script_content
    : false;

  return (
    <Surface id="project-extension-operations" className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSettings.extensions.title")}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t("projectSettings.extensions.description")}
          </p>
        </div>
        {selectedTarget ? (
          <Chip tone="accent">
            {t("projectSettings.extensions.targeting", { target: selectedTarget.label })}
          </Chip>
        ) : null}
      </div>

      {notice ? (
        <div className="rounded-[1rem] border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      ) : null}
      <ErrorBanner error={assignMutation.error} fallback={t("projectSettings.extensions.failed")} />
      <ErrorBanner error={unassignMutation.error} fallback={t("projectSettings.extensions.failed")} />
      <ErrorBanner error={updateVersionMutation.error} fallback={t("projectSettings.extensions.failed")} />
      <ErrorBanner error={updateEditorMutation.error} fallback={t("projectSettings.extensions.failed")} />

      <div className="grid gap-3 md:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)]">
        <SelectField
          label={t("projectSettings.extensions.targetAgent")}
          value={selectedTarget?.agentId ?? ""}
          onChange={(event) => {
            setSelectedTargetAgentId(event.target.value);
            setEditorSelection(null);
            setNotice(null);
            setPendingVersionConflict(null);
          }}
          options={targetOptions.map((target) => ({
            value: target.agentId,
            label: formatTargetLabel(target),
          }))}
          helperText={targetOptions.length === 0 ? t("projectSettings.extensions.noTargets") : undefined}
        />
        {selectedTarget ? (
          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3 text-sm text-[var(--text-secondary)]">
            <div className="flex flex-wrap items-center gap-2">
              <Chip tone="neutral">{t(`projectSettings.extensions.target.${selectedTarget.role}` as const)}</Chip>
              <span className="font-medium text-[var(--text-primary)]">{selectedTarget.label}</span>
            </div>
            <p className="mt-2 text-xs leading-5 text-[var(--text-tertiary)]">{selectedTarget.subtitle}</p>
          </div>
        ) : null}
      </div>

      {usableQuery.isPending ? (
        <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3 text-sm text-[var(--text-secondary)]">
          {t("projectSettings.extensions.loading")}
        </div>
      ) : usableQuery.error ? (
        <ErrorBanner error={usableQuery.error} fallback={t("projectSettings.extensions.failed")} />
      ) : usableItems.length === 0 ? (
        <EmptyState
          title={t("projectSettings.extensions.emptyTitle")}
          description={t("projectSettings.extensions.emptyDescription")}
        />
      ) : (
        <div className="grid gap-4">
          {usableItems.map((item) => {
            const rights = normalizeEntitlementRights(item.entitlement.rights);
            const canAssign = rights.can_assign;
            const targetReady = Boolean(selectedTarget);
            const installReady = Boolean(item.installed?.enabled);
            const derivedAssignments = item.derivedAssignments;
            const targetAssignment = item.targetAssignment;
            const assignedVersion = targetAssignment?.version ?? null;
            const installedVersion = item.installed?.version ?? item.catalog.version;
            const versionDrift = Boolean(assignedVersion && assignedVersion !== installedVersion);
            const versionActionBlocked = versionDrift && !rights.can_upgrade_version;
            const showVersionConflict = pendingVersionConflict?.extensionId === item.catalog.extension_id;
            return (
              <div
                key={`${item.catalog.extension_id}:${selectedTarget?.agentId ?? "none"}`}
                className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="space-y-3">
                    <div className="flex flex-wrap gap-2">
                      <Chip tone="info">{describeExtensionType(item.catalog.extension_type, language)}</Chip>
                      <Chip tone="neutral">{describeExtensionSourceType(item.catalog.source_type, language)}</Chip>
                      <Chip tone="warning">{describeExtensionTrustTier(item.catalog.trust_tier, language)}</Chip>
                    </div>
                    <div>
                      <h3 className="text-base font-semibold text-[var(--text-primary)]">
                        {item.catalog.display_name}
                      </h3>
                      <p className="mt-1 break-all font-mono text-xs text-[var(--text-secondary)]">
                        {item.catalog.extension_id}
                      </p>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {item.assignedToSelectedTarget ? (
                      <Chip tone="success">{t("projectSettings.extensions.assigned")}</Chip>
                    ) : (
                      <Chip tone="neutral">{t("projectSettings.extensions.notAssigned")}</Chip>
                    )}
                    {!installReady ? (
                      <Chip tone="warning">{t("projectSettings.extensions.notReady")}</Chip>
                    ) : null}
                  </div>
                </div>

                <p className="mt-3 text-sm leading-6 text-[var(--text-secondary)]">
                  {item.catalog.description}
                </p>

                <div className="mt-4 flex flex-wrap gap-2">
                  <Chip tone={rights.can_edit_local_copy ? "success" : "neutral"}>
                    {rights.can_edit_local_copy
                      ? t("projectSettings.extensions.right.editEnabled")
                      : t("projectSettings.extensions.right.editDisabled")}
                  </Chip>
                  <Chip tone={rights.can_pin_version ? "neutral" : "warning"}>
                    {rights.can_pin_version
                      ? t("projectSettings.extensions.right.pinEnabled")
                      : t("projectSettings.extensions.right.pinDisabled")}
                  </Chip>
                  <Chip tone={rights.can_upgrade_version ? "neutral" : "warning"}>
                    {rights.can_upgrade_version
                      ? t("projectSettings.extensions.right.upgradeEnabled")
                      : t("projectSettings.extensions.right.upgradeDisabled")}
                  </Chip>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <ActionLink href={`/extensions/${encodeURIComponent(item.catalog.extension_id)}`} variant="subtle" className="px-3">
                    {t("projectSettings.extensions.openExtension")}
                  </ActionLink>
                  {item.assignedToSelectedTarget ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={!targetReady || !canAssign || unassignMutation.isPending}
                      onClick={() => {
                        setNotice(null);
                        unassignMutation.mutate(item);
                      }}
                    >
                      {t("projectSettings.extensions.unassign")}
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      disabled={!targetReady || !installReady || !canAssign || assignMutation.isPending}
                      onClick={() => {
                        setNotice(null);
                        assignMutation.mutate(item);
                      }}
                    >
                      {t("projectSettings.extensions.assign")}
                    </Button>
                  )}
                </div>

                {!installReady ? (
                  <p className="mt-3 text-xs leading-5 text-[var(--text-tertiary)]">
                    {t("projectSettings.extensions.installBlocked")}
                  </p>
                ) : null}
                {!canAssign ? (
                  <p className="mt-3 text-xs leading-5 text-[var(--text-tertiary)]">
                    {t("projectSettings.extensions.assignBlocked")}
                  </p>
                ) : null}

                {item.assignedToSelectedTarget && assignedVersion ? (
                  <div className="mt-4 rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <h4 className="text-sm font-semibold text-[var(--text-primary)]">
                          {t("projectSettings.extensions.versionTitle")}
                        </h4>
                        <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                          {t("projectSettings.extensions.versionDescription")}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <Chip tone="neutral">
                          {t("projectSettings.extensions.versionAssigned", { version: assignedVersion })}
                        </Chip>
                        <Chip tone={versionDrift ? "warning" : "success"}>
                          {t("projectSettings.extensions.versionInstalled", { version: installedVersion })}
                        </Chip>
                      </div>
                    </div>

                    {versionDrift ? (
                      <div className="mt-4 flex flex-wrap items-center gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={!installReady || versionActionBlocked || updateVersionMutation.isPending}
                          onClick={() => {
                            setNotice(null);
                            setPendingVersionConflict(null);
                            updateVersionMutation.mutate({ item });
                          }}
                        >
                          {t("projectSettings.extensions.updateVersion")}
                        </Button>
                        {versionActionBlocked ? (
                          <p className="text-xs leading-5 text-[var(--text-tertiary)]">
                            {t("projectSettings.extensions.versionUpgradeBlocked")}
                          </p>
                        ) : (
                          <p className="text-xs leading-5 text-[var(--text-tertiary)]">
                            {t("projectSettings.extensions.versionUpgradeHint")}
                          </p>
                        )}
                      </div>
                    ) : (
                      <p className="mt-4 text-xs leading-5 text-[var(--text-tertiary)]">
                        {t("projectSettings.extensions.versionPinned")}
                      </p>
                    )}

                    {showVersionConflict ? (
                      <div className="mt-4 rounded-[0.9rem] border border-amber-200 bg-amber-50 px-3 py-3 text-sm text-amber-900">
                        <p>{pendingVersionConflict.message}</p>
                        <div className="mt-3 flex flex-wrap gap-2">
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => setPendingVersionConflict(null)}
                          >
                            {t("projectSettings.extensions.versionConflictCancel")}
                          </Button>
                          <Button
                            size="sm"
                            onClick={() => {
                              setNotice(null);
                              updateVersionMutation.mutate({ item, conflictAction: "overwrite" });
                            }}
                          >
                            {t("projectSettings.extensions.versionConflictConfirm", {
                              version: pendingVersionConflict.targetVersion,
                            })}
                          </Button>
                        </div>
                      </div>
                    ) : null}
                  </div>
                ) : null}

                {derivedAssignments.length > 0 ? (
                  <div className="mt-4 rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <h4 className="text-sm font-semibold text-[var(--text-primary)]">
                          {t("projectSettings.extensions.customizationTitle")}
                        </h4>
                        <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                          {t("projectSettings.extensions.customizationDescription")}
                        </p>
                      </div>
                      <Chip tone="neutral">
                        {t("projectSettings.extensions.localCopyCount", { count: derivedAssignments.length })}
                      </Chip>
                    </div>
                    <div className="mt-4 grid gap-3">
                      {derivedAssignments.map((assignment) => {
                        const canEditLocalCopy = rights.can_edit_local_copy
                          && Boolean(assignment.local_path)
                          && assignment.local_state !== "missing";
                        const editorSelected = editorSelection?.targetAgentId === selectedTarget?.agentId
                          && editorSelection.skillName === assignment.name;
                        return (
                          <div
                            key={`${item.catalog.extension_id}:${assignment.name}:${assignment.local_path ?? "missing"}`}
                            className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-3">
                              <div>
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="text-sm font-semibold text-[var(--text-primary)]">
                                    {assignment.template_name ?? assignment.name}
                                  </span>
                                  {assignment.local_state ? (
                                    <Chip tone={localStateTone(assignment.local_state)}>
                                      {t(`projectSettings.skills.localState.${assignment.local_state}` as const)}
                                    </Chip>
                                  ) : null}
                                </div>
                                <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                                  {t("projectSettings.extensions.localCopySummary", {
                                    version: assignment.version ?? "latest",
                                    source: t(`projectSettings.skills.source.${assignment.source ?? "builtin"}` as const),
                                  })}
                                </p>
                              </div>
                              <Button
                                size="sm"
                                variant={editorSelected ? "primary" : "secondary"}
                                disabled={!canEditLocalCopy}
                                onClick={() => setEditorSelection({
                                  extensionId: item.catalog.extension_id,
                                  extensionLabel: item.catalog.display_name,
                                  skillName: assignment.name,
                                  targetAgentId: selectedTarget?.agentId ?? "",
                                  localPath: assignment.local_path ?? null,
                                })}
                              >
                                {t("projectSettings.extensions.editLocalCopy")}
                              </Button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ) : item.assignedToSelectedTarget ? (
                  <p className="mt-4 text-xs leading-5 text-[var(--text-tertiary)]">
                    {t("projectSettings.extensions.noLocalCopies")}
                  </p>
                ) : null}
              </div>
            );
          })}
        </div>
      )}

      <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="text-base font-semibold text-[var(--text-primary)]">
              {t("projectSettings.extensions.editorTitle")}
            </h3>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {editorSelection
                ? t("projectSettings.extensions.editorContext", {
                    extension: editorSelection.extensionLabel,
                    skill: editorSelection.skillName,
                  })
                : t("projectSettings.extensions.editorEmpty")}
            </p>
          </div>
          {editorSelection?.localPath ? (
            <Chip tone="neutral">
              {t("projectSettings.skills.editorPathLabel", { path: editorSelection.localPath })}
            </Chip>
          ) : null}
        </div>

        {!editorSelection ? (
          <div className="mt-4 rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3 text-sm text-[var(--text-secondary)]">
            {t("projectSettings.extensions.editorPrompt")}
          </div>
        ) : contentQuery.isPending ? (
          <div className="mt-4 rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3 text-sm text-[var(--text-secondary)]">
            {t("projectSettings.skills.editorLoading")}
          </div>
        ) : contentQuery.error ? (
          <ErrorBanner error={contentQuery.error} fallback={t("projectSettings.extensions.failed")} className="mt-4" />
        ) : contentQuery.data ? (
          <>
            <p className="mt-4 text-xs leading-5 text-[var(--text-tertiary)]">
              {t("projectSettings.skills.editorTemplateIsolation")}
            </p>
            <div className="mt-4 grid gap-3">
              <label className="block">
                <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">
                  {t("projectSettings.skills.editorSkillMarkdown")}
                </span>
                <textarea
                  value={activeEditorDraft.skillMarkdown}
                  onChange={(event) => setEditorDraft({
                    ...activeEditorDraft,
                    skillMarkdown: event.target.value,
                  })}
                  rows={10}
                  className={EDITOR_TEXTAREA_CLASS}
                />
              </label>
              <label className="block">
                <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">
                  {t("projectSettings.skills.editorScriptContent")}
                </span>
                <textarea
                  value={activeEditorDraft.scriptContent}
                  onChange={(event) => setEditorDraft({
                    ...activeEditorDraft,
                    scriptContent: event.target.value,
                  })}
                  rows={12}
                  className={EDITOR_TEXTAREA_CLASS}
                />
              </label>
            </div>
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs leading-5 text-[var(--text-tertiary)]">
                {t("projectSettings.extensions.editorHelper")}
              </p>
              <Button
                variant={editorDirty ? "primary" : "secondary"}
                disabled={
                  updateEditorMutation.isPending
                  || !editorDirty
                  || activeEditorDraft.skillMarkdown.trim().length === 0
                  || activeEditorDraft.scriptContent.trim().length === 0
                  || !editorSelection
                }
                onClick={() => {
                  if (!editorSelection) {
                    return;
                  }
                  setNotice(null);
                  updateEditorMutation.mutate({
                    targetAgentId: editorSelection.targetAgentId,
                    skillName: editorSelection.skillName,
                    skillMarkdown: activeEditorDraft.skillMarkdown,
                    scriptContent: activeEditorDraft.scriptContent,
                  });
                }}
              >
                {updateEditorMutation.isPending
                  ? t("projectSettings.skills.editorSaving")
                  : t("projectSettings.skills.editorSave")}
              </Button>
            </div>
          </>
        ) : null}
      </div>
    </Surface>
  );
}

function assignmentMatchesTarget(
  assignment: ProjectExtensionAssignment,
  target: SkillTargetOption | null,
) {
  if (!target) {
    return false;
  }
  if (target.role === "keeper") {
    return assignment.assignment_type === "project";
  }
  return assignment.assignment_type === "agent" && assignment.agent_id === target.agentId;
}

function buildEditorKey(content: ProjectInstalledSkillContentInfo) {
  return `${content.target_agent_id}:${content.skill_name}:${content.local_path ?? ""}`;
}

function formatTargetLabel(target: SkillTargetOption) {
  return target.groupId ? `${target.label} (${target.groupId})` : target.label;
}

function localStateTone(value: "clean" | "dirty" | "missing") {
  if (value === "clean") {
    return "success";
  }
  if (value === "dirty") {
    return "warning";
  }
  return "danger";
}

function normalizeEntitlementRights(
  rights: PlatformExtensionEntitlementRights | undefined,
): Required<PlatformExtensionEntitlementRights> {
  return {
    can_assign: rights?.can_assign ?? true,
    can_edit_local_copy: rights?.can_edit_local_copy ?? true,
    can_pin_version: rights?.can_pin_version ?? true,
    can_upgrade_version: rights?.can_upgrade_version ?? true,
    can_override_source: rights?.can_override_source ?? false,
    can_promote_shared: rights?.can_promote_shared ?? false,
  };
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
  className = "",
}: {
  error: unknown;
  fallback: string;
  className?: string;
}) {
  if (!error) {
    return null;
  }
  return (
    <div className={`rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 ${className}`.trim()}>
      {getErrorMessage(error, fallback)}
    </div>
  );
}
