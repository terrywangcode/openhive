"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { CheckboxCard } from "@/components/ui/checkbox-card";
import { Chip } from "@/components/ui/chip";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { TextField } from "@/components/ui/text-field";
import { ApiError, projectsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type {
  InstalledSkillAssignmentInfo,
  ProjectDetail,
  ProjectSkillCatalogItem,
  ProjectSkillInstallGrantInfo,
  ProjectSkillInstallResponse,
  ProjectSkillPolicyInfo,
  ProjectSkillPolicyUpdateRequest,
  ProjectSkillUpgradeResponse,
} from "@/types/api";

type ActorRole = "pm" | "admin" | "system";
type TargetAgentRole = "keeper" | "scout";
type SkillPolicyDraft = ProjectSkillPolicyUpdateRequest["install_grants"];
type SkillTargetOption = {
  agentId: string;
  role: TargetAgentRole;
  groupId: string | null;
  label: string;
  subtitle: string;
};
type InstalledSkillEditorDraft = {
  key: string;
  skillMarkdown: string;
  scriptContent: string;
};

const ACTOR_ROLES: readonly ActorRole[] = ["pm", "admin", "system"];
const TARGET_ROLES: readonly TargetAgentRole[] = ["keeper", "scout"];

type SkillSettingsMode = "assignments" | "governance";

export function ProjectSkillAssignmentsSection({
  projectId,
  project,
  surfaceId = "project-skill-assignments",
}: {
  projectId: string;
  project: ProjectDetail;
  surfaceId?: string | undefined;
}) {
  return (
    <ProjectSkillSettingsSection
      mode="assignments"
      projectId={projectId}
      project={project}
      surfaceId={surfaceId}
    />
  );
}

export function ProjectSkillGovernanceSection({
  projectId,
  project,
  surfaceId = "project-skill-governance",
}: {
  projectId: string;
  project: ProjectDetail;
  surfaceId?: string | undefined;
}) {
  return (
    <ProjectSkillSettingsSection
      mode="governance"
      projectId={projectId}
      project={project}
      surfaceId={surfaceId}
    />
  );
}

function ProjectSkillSettingsSection({
  mode,
  projectId,
  project,
  surfaceId,
}: {
  mode: SkillSettingsMode;
  projectId: string;
  project: ProjectDetail;
  surfaceId: string;
}) {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const { t } = useDashboardLanguage();
  const isAdmin = user?.role === "admin";
  const isGovernanceMode = mode === "governance";
  const actualActorRole: ActorRole = isAdmin ? "admin" : "pm";
  const [draftPolicy, setDraftPolicy] = useState<SkillPolicyDraft | null>(null);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [installNotice, setInstallNotice] = useState<string | null>(null);
  const [rawSelectedTargetAgentId, setSelectedTargetAgentId] = useState<string>(
    project.agents.find((agent) => agent.agent_type === "keeper")?.agent_id
      ?? project.scouts[0]?.agent_id
      ?? `keeper:${project.project_id}`,
  );
  const [installMode, setInstallMode] = useState<"catalog" | "override">("catalog");
  const [overrideReason, setOverrideReason] = useState("");
  const [overrideSkillName, setOverrideSkillName] = useState("");
  const [runtimeName, setRuntimeName] = useState("");
  const [overrideVersion, setOverrideVersion] = useState("");
  const [overrideSource, setOverrideSource] = useState<"builtin" | "project-local">("builtin");
  const [selectedManagedSkillName, setSelectedManagedSkillName] = useState("");
  const [upgradeTargetVersion, setUpgradeTargetVersion] = useState("");
  const [installConflict, setInstallConflict] = useState<ProjectSkillInstallResponse | null>(null);
  const [upgradeConflict, setUpgradeConflict] = useState<ProjectSkillUpgradeResponse | null>(null);
  const [installedSkillEditorDraft, setInstalledSkillEditorDraft] = useState<InstalledSkillEditorDraft>({
    key: "",
    skillMarkdown: "",
    scriptContent: "",
  });

  const effectiveCatalogActorRole: ActorRole = actualActorRole;

  const policyQuery = useQuery({
    queryKey: ["project-skill-policy", projectId],
    queryFn: () => projectsApi.getSkillPolicy(projectId),
    enabled: isGovernanceMode,
  });

  const keeperCatalogQuery = useQuery({
    queryKey: ["project-skill-catalog", projectId, effectiveCatalogActorRole, "keeper"],
    queryFn: () => projectsApi.getSkillCatalog(projectId, "keeper"),
  });

  const scoutCatalogQuery = useQuery({
    queryKey: ["project-skill-catalog", projectId, effectiveCatalogActorRole, "scout"],
    queryFn: () => projectsApi.getSkillCatalog(projectId, "scout"),
  });

  const keeperOptionsQuery = useQuery({
    queryKey: ["project-skill-catalog-options", projectId, "keeper"],
    queryFn: () => projectsApi.getSkillCatalog(projectId, "keeper"),
    enabled: isAdmin,
  });

  const scoutOptionsQuery = useQuery({
    queryKey: ["project-skill-catalog-options", projectId, "scout"],
    queryFn: () => projectsApi.getSkillCatalog(projectId, "scout"),
    enabled: isAdmin,
  });

  const basePolicy = policyQuery.data?.install_grants ?? null;
  const policy = draftPolicy ?? basePolicy;

  const targetOptions = useMemo<SkillTargetOption[]>(
    () => {
      const keeperAgentId = project.agents.find((agent) => agent.agent_type === "keeper")?.agent_id ?? `keeper:${project.project_id}`;
      const options: SkillTargetOption[] = [
        {
          agentId: keeperAgentId,
          role: "keeper",
          groupId: null,
          label: t("projectSettings.skills.target.keeper"),
          subtitle: t("projectSettings.skills.keeperInstallHelper"),
        },
      ];
      for (const scout of project.scouts) {
        options.push({
          agentId: scout.agent_id,
          role: "scout",
          groupId: scout.group_id,
          label: scout.group_name,
          subtitle: t("projectSettings.skills.targetAgentScoutSummary", { groupId: scout.group_id }),
        });
      }
      return options;
    },
    [project, t],
  );

  const selectedTargetAgentId = targetOptions.some((target) => target.agentId === rawSelectedTargetAgentId)
    ? rawSelectedTargetAgentId
    : targetOptions[0]?.agentId ?? "";
  const installedKeeperSkills = project.keeper_installed_skills ?? [];
  const keeperSkillAssignments = normalizeSkillAssignments(
    project.keeper_skill_assignments,
    installedKeeperSkills,
  );
  const selectedTarget = targetOptions.find((target) => target.agentId === selectedTargetAgentId) ?? targetOptions[0] ?? null;
  const selectedTargetRole = selectedTarget?.role ?? "keeper";
  const selectedScout = project.scouts.find((scout) => scout.agent_id === selectedTarget?.agentId) ?? null;
  const installedScoutSkills = selectedScout?.installed_skills ?? [];
  const selectedScoutAssignments = normalizeSkillAssignments(selectedScout?.installed_skill_assignments, installedScoutSkills);
  const activeManagedSkills = selectedTargetRole === "keeper" ? installedKeeperSkills : installedScoutSkills;
  const activeManagedAssignments = selectedTargetRole === "keeper" ? keeperSkillAssignments : selectedScoutAssignments;
  const effectiveManagedSkillName = activeManagedSkills.includes(selectedManagedSkillName)
    ? selectedManagedSkillName
    : activeManagedSkills[0] ?? "";
  const selectedManagedAssignment = activeManagedAssignments.find((assignment) => assignment.name === effectiveManagedSkillName) ?? null;
  const selectedManagedVersion = selectedManagedAssignment?.version ?? "latest";
  const selectedManagedSource = selectedManagedAssignment?.source ?? "builtin";
  const selectedManagedTargetAgentId = selectedTarget?.agentId ?? null;
  const selectedManagedEditorKey = `${selectedManagedTargetAgentId ?? ""}:${effectiveManagedSkillName}:${selectedManagedAssignment?.local_path ?? ""}`;
  const selectedManagedHasEditableLocalCopy = Boolean(
    selectedManagedAssignment?.local_path && selectedManagedAssignment.local_state !== "missing",
  );
  const uniqueScoutSkills = useMemo(
    () => {
      const seen = new Set<string>();
      const unique: InstalledSkillAssignmentInfo[] = [];
      for (const scout of project.scouts ?? []) {
        for (const assignment of normalizeSkillAssignments(scout.installed_skill_assignments, scout.installed_skills)) {
          const key = `${assignment.name}@@${assignment.version}@@${assignment.source}`;
          if (seen.has(key)) {
            continue;
          }
          seen.add(key);
          unique.push(assignment);
        }
      }
      return unique;
    },
    [project.scouts],
  );
  const totalScoutAssignments = useMemo(
    () => (project.scouts ?? []).reduce(
      (sum, scout) => sum + normalizeSkillAssignments(scout.installed_skill_assignments, scout.installed_skills).length,
      0,
    ),
    [project.scouts],
  );

  const installedSkillContentQuery = useQuery({
    queryKey: ["project-skill-installed-content", projectId, selectedManagedTargetAgentId, effectiveManagedSkillName],
    queryFn: () => projectsApi.getInstalledSkillContent(
      projectId,
      effectiveManagedSkillName,
      selectedManagedTargetAgentId ?? "",
    ),
    enabled: Boolean(selectedManagedTargetAgentId && effectiveManagedSkillName && selectedManagedHasEditableLocalCopy),
  });

  const isDirty = policy !== null
    && basePolicy !== null
    && JSON.stringify(policy) !== JSON.stringify(basePolicy);
  const activeInstalledSkillEditorDraft = installedSkillEditorDraft.key === selectedManagedEditorKey
    ? installedSkillEditorDraft
    : {
        key: selectedManagedEditorKey,
        skillMarkdown: installedSkillContentQuery.data?.skill_markdown ?? "",
        scriptContent: installedSkillContentQuery.data?.script_content ?? "",
      };
  const editorIsDirty = installedSkillContentQuery.data
    ? activeInstalledSkillEditorDraft.skillMarkdown !== installedSkillContentQuery.data.skill_markdown
      || activeInstalledSkillEditorDraft.scriptContent !== installedSkillContentQuery.data.script_content
    : false;

  const saveMutation = useMutation({
    mutationFn: (nextPolicy: SkillPolicyDraft) => projectsApi.updateSkillPolicy(projectId, { install_grants: nextPolicy }),
    onSuccess: async (data) => {
      setDraftPolicy(data.install_grants);
      setSaveNotice(t("projectSettings.skills.saved"));
      setInstallNotice(null);
      await queryClient.invalidateQueries({ queryKey: ["project-skill-policy", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["project-skill-catalog", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["project-skill-catalog-options", projectId] });
    },
  });

  const installMutation = useMutation({
    mutationFn: (payload: {
      skillName: string;
      source?: "builtin" | "project-local";
      version?: string | null;
      runtimeName?: string | null;
      conflictAction?: "overwrite" | null;
    }) => projectsApi.installSkill(projectId, {
      target_agent_id: selectedTarget?.agentId ?? null,
      skill_name: payload.skillName,
      runtime_name: payload.runtimeName ?? null,
      source: payload.source ?? null,
      version: payload.version ?? null,
      install_mode: installMode,
      override_reason: installMode === "override" ? overrideReason.trim() || null : null,
      conflict_action: payload.conflictAction ?? null,
    }),
    onSuccess: async (data) => {
      setInstallNotice(data.message);
      if (data.status === "conflict") {
        setInstallConflict(data);
        return;
      }
      setInstallConflict(null);
      setUpgradeConflict(null);
      await queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["project-skill-catalog", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["project-skill-catalog-options", projectId] });
    },
  });

  const upgradeMutation = useMutation({
    mutationFn: (payload: {
      skillName: string;
      targetVersion: string;
      conflictAction?: "overwrite" | null;
    }) => projectsApi.upgradeSkill(projectId, {
      target_agent_id: selectedTarget?.agentId ?? null,
      skill_name: payload.skillName,
      target_version: payload.targetVersion,
      install_mode: installMode,
      override_reason: installMode === "override" ? overrideReason.trim() || null : null,
      conflict_action: payload.conflictAction ?? null,
    }),
    onSuccess: async (data) => {
      setInstallNotice(data.message);
      if (data.status === "conflict") {
        setUpgradeConflict(data);
        return;
      }
      setUpgradeConflict(null);
      setInstallConflict(null);
      await queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    },
  });

  const removeMutation = useMutation({
    mutationFn: (payload: {
      skillName: string;
    }) => projectsApi.removeSkill(projectId, {
      target_agent_id: selectedTarget?.agentId ?? null,
      skill_name: payload.skillName,
      install_mode: installMode,
      override_reason: installMode === "override" ? overrideReason.trim() || null : null,
    }),
    onSuccess: async (data) => {
      setInstallNotice(data.message);
      setInstallConflict(null);
      setUpgradeConflict(null);
      await queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    },
  });

  const updateInstalledContentMutation = useMutation({
    mutationFn: (payload: {
      skillName: string;
      targetAgentId: string;
      skillMarkdown: string;
      scriptContent: string;
    }) => projectsApi.updateInstalledSkillContent(projectId, payload.skillName, {
      target_agent_id: payload.targetAgentId,
      skill_markdown: payload.skillMarkdown,
      script_content: payload.scriptContent,
    }),
    onSuccess: async (data) => {
      setInstallNotice(t("projectSettings.skills.editorSaved"));
      setInstalledSkillEditorDraft({
        key: `${data.target_agent_id}:${data.skill_name}:${data.local_path ?? ""}`,
        skillMarkdown: data.skill_markdown,
        scriptContent: data.script_content,
      });
      await queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      await queryClient.invalidateQueries({
        queryKey: ["project-skill-installed-content", projectId, data.target_agent_id, data.skill_name],
      });
    },
  });

  const updateGrant = (
    actorRole: ActorRole,
    targetRole: TargetAgentRole,
    updater: (grant: ProjectSkillInstallGrantInfo) => ProjectSkillInstallGrantInfo,
  ) => {
    if (!basePolicy) {
      return;
    }
    setSaveNotice(null);
    setDraftPolicy((current) => {
      const next = cloneSkillPolicyMatrix(current ?? basePolicy);
      next[actorRole][targetRole] = normalizeGrant(updater(next[actorRole][targetRole]));
      return next;
    });
  };

  const surfaceTitle = isGovernanceMode
    ? t("projectSettings.skills.title")
    : t("projectSettings.skillAssignments.title");
  const surfaceDescription = isGovernanceMode
    ? t("projectSettings.skills.description")
    : t("projectSettings.skillAssignments.description");

  if (isGovernanceMode && (policyQuery.isPending || !policy)) {
    return (
      <Surface className="space-y-3">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{surfaceTitle}</h2>
        <div className="text-sm text-[var(--text-secondary)]">{t("projectSettings.skills.loading")}</div>
      </Surface>
    );
  }

  if (isGovernanceMode && policyQuery.error) {
    return (
      <Surface className="space-y-3">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{surfaceTitle}</h2>
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {policyQuery.error instanceof ApiError ? policyQuery.error.message : t("projectSettings.skills.failed")}
        </div>
      </Surface>
    );
  }

  const previewCatalogs: Record<TargetAgentRole, ProjectSkillCatalogItem[]> = {
    keeper: keeperCatalogQuery.data?.items ?? [],
    scout: scoutCatalogQuery.data?.items ?? [],
  };
  const optionCatalogs: Record<TargetAgentRole, ProjectSkillCatalogItem[]> = {
    keeper: keeperOptionsQuery.data?.items ?? previewCatalogs.keeper,
    scout: scoutOptionsQuery.data?.items ?? previewCatalogs.scout,
  };
  const installCatalogs: Record<TargetAgentRole, ProjectSkillCatalogItem[]> = {
    keeper: isAdmin ? optionCatalogs.keeper : previewCatalogs.keeper,
    scout: isAdmin ? optionCatalogs.scout : previewCatalogs.scout,
  };
  const visibleActorRoles = isAdmin ? ACTOR_ROLES : ([effectiveCatalogActorRole] as const);

  return (
    <Surface id={surfaceId} className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">{surfaceTitle}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {surfaceDescription}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone={isAdmin ? "accent" : "neutral"}>
            {isGovernanceMode
              ? (isAdmin ? t("projectSettings.skills.adminMode") : t("projectSettings.skills.readOnlyMode"))
              : t(`projectSettings.skills.role.${actualActorRole}` as const)}
          </Chip>
          {isGovernanceMode && isAdmin && policy ? (
            <Button
              variant={isDirty ? "primary" : "secondary"}
              onClick={() => saveMutation.mutate(policy)}
              disabled={!isDirty || saveMutation.isPending}
            >
              {saveMutation.isPending ? t("projectSettings.skills.saving") : t("projectSettings.skills.save")}
            </Button>
          ) : null}
          {!isGovernanceMode && isAdmin ? (
            <ActionLink href="/admin/skill-governance" variant="subtle" className="px-3">
              {t("projectSettings.skillAssignments.openGovernance")}
            </ActionLink>
          ) : null}
        </div>
      </div>

      {isGovernanceMode && saveNotice ? (
        <div className="rounded-[1rem] border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {saveNotice}
        </div>
      ) : null}
      {!isGovernanceMode && installNotice ? (
        <div className="rounded-[1rem] border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900">
          {installNotice}
        </div>
      ) : null}
      {isGovernanceMode && saveMutation.error instanceof ApiError ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {saveMutation.error.message}
        </div>
      ) : null}
      {!isGovernanceMode && installMutation.error instanceof ApiError ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {installMutation.error.message}
        </div>
      ) : null}
      {!isGovernanceMode && upgradeMutation.error instanceof ApiError ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {upgradeMutation.error.message}
        </div>
      ) : null}
      {!isGovernanceMode && removeMutation.error instanceof ApiError ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {removeMutation.error.message}
        </div>
      ) : null}
      {!isGovernanceMode && updateInstalledContentMutation.error instanceof ApiError ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {updateInstalledContentMutation.error.message}
        </div>
      ) : null}

      <div className={isGovernanceMode ? "grid gap-4" : "space-y-4"}>
        {!isGovernanceMode ? (
        <div className="space-y-4">
          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("projectSettings.skills.assignmentsTitle")}</h3>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("projectSettings.skills.assignmentsDescription")}
                </p>
              </div>
              <Chip tone="neutral">{t("projectSettings.skills.scoutCount", { count: project.scouts.length })}</Chip>
            </div>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <AssignmentSummaryCard
                title={t("projectSettings.skills.target.keeper")}
                items={keeperSkillAssignments}
                emptyMessage={t("projectSettings.skills.noneInstalled")}
              />
              <AssignmentSummaryCard
                title={t("projectSettings.skills.target.scout")}
                items={uniqueScoutSkills}
                emptyMessage={t("projectSettings.skills.noneInstalled")}
                footer={t("projectSettings.skills.scoutAssignments", { count: totalScoutAssignments })}
              />
            </div>
          </div>

          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("projectSettings.skills.catalogTitle")}</h3>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("projectSettings.skills.catalogDescription")}
                </p>
              </div>
              <Chip tone="neutral">{t(`projectSettings.skills.role.${effectiveCatalogActorRole}` as const)}</Chip>
            </div>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              {TARGET_ROLES.map((targetRole) => (
                <CatalogSummaryCard
                  key={targetRole}
                  title={t(`projectSettings.skills.target.${targetRole}` as const)}
                  actorRole={effectiveCatalogActorRole}
                  items={previewCatalogs[targetRole]}
                  isPending={targetRole === "keeper" ? keeperCatalogQuery.isPending : scoutCatalogQuery.isPending}
                  error={targetRole === "keeper" ? keeperCatalogQuery.error : scoutCatalogQuery.error}
                />
              ))}
            </div>
          </div>

          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("projectSettings.skills.installTitle")}</h3>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("projectSettings.skills.installDescription")}
                </p>
              </div>
              <Chip tone="accent">{t(`projectSettings.skills.role.${actualActorRole}` as const)}</Chip>
            </div>

            <div className="mt-4 grid gap-3 md:grid-cols-2">
              <SelectField
                label={t("projectSettings.skills.targetAgent")}
                value={selectedTarget?.agentId ?? ""}
                onChange={(event) => {
                  setSelectedTargetAgentId(event.target.value);
                  setInstallNotice(null);
                  setInstallConflict(null);
                  setUpgradeConflict(null);
                }}
                options={targetOptions.map((target) => ({
                  value: target.agentId,
                  label: formatTargetOptionLabel(target, t),
                }))}
                helperText={targetOptions.length === 0 ? t("projectSettings.skills.noTargets") : undefined}
              />
              <TextField
                label={t("projectSettings.skills.runtimeName")}
                value={runtimeName}
                onChange={(event) => {
                  setRuntimeName(event.target.value);
                  setInstallConflict(null);
                }}
                placeholder={t("projectSettings.skills.runtimeNamePlaceholder")}
                helperText={t("projectSettings.skills.runtimeNameHelper")}
              />
            </div>

            {selectedTarget ? (
              <div className="mt-3 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Chip tone="neutral">{t(`projectSettings.skills.target.${selectedTarget.role}` as const)}</Chip>
                  <Chip tone="accent">{selectedTarget.label}</Chip>
                </div>
                <p className="mt-2 text-xs text-[var(--text-tertiary)]">{selectedTarget.subtitle}</p>
              </div>
            ) : null}

            {installConflict ? (
              <div className="mt-3 rounded-[1rem] border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
                <div className="font-semibold">{t("projectSettings.skills.conflictTitle")}</div>
                <p className="mt-1">{installConflict.message}</p>
                <p className="mt-2 text-xs leading-5 text-amber-800">
                  {t("projectSettings.skills.installConflictHelper")}
                </p>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <Button
                    variant="secondary"
                    disabled={installMutation.isPending}
                    onClick={() => installMutation.mutate({
                      skillName: installConflict.template_name,
                      source: installConflict.source,
                      runtimeName: installConflict.skill_name,
                      conflictAction: "overwrite",
                    })}
                  >
                    {t("projectSettings.skills.overwriteInstall")}
                  </Button>
                </div>
              </div>
            ) : null}

            {upgradeConflict ? (
              <div className="mt-3 rounded-[1rem] border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
                <div className="font-semibold">{t("projectSettings.skills.conflictTitle")}</div>
                <p className="mt-1">{upgradeConflict.message}</p>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <Button
                    variant="secondary"
                    disabled={upgradeMutation.isPending || upgradeTargetVersion.trim().length === 0}
                    onClick={() => upgradeMutation.mutate({
                      skillName: upgradeConflict.skill_name,
                      targetVersion: upgradeTargetVersion.trim(),
                      conflictAction: "overwrite",
                    })}
                  >
                    {t("projectSettings.skills.overwriteUpgrade")}
                  </Button>
                </div>
              </div>
            ) : null}

            {isAdmin ? (
              <div className="mt-3 grid gap-3 md:grid-cols-[11rem_1fr]">
                <SelectField
                  label={t("projectSettings.skills.installMode")}
                  value={installMode}
                  onChange={(event) => setInstallMode(event.target.value as "catalog" | "override")}
                  options={[
                    { value: "catalog", label: t("projectSettings.skills.installMode.catalog") },
                    { value: "override", label: t("projectSettings.skills.installMode.override") },
                  ]}
                />
                <label className="block">
                  <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">
                    {t("projectSettings.skills.overrideReason")}
                  </span>
                  <textarea
                    value={overrideReason}
                    onChange={(event) => setOverrideReason(event.target.value)}
                    rows={2}
                    disabled={installMode !== "override"}
                    placeholder={t("projectSettings.skills.overrideReasonPlaceholder")}
                    className="w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3.5 py-2.5 text-sm text-[var(--text-primary)] transition outline-none hover:border-[var(--border-strong)] focus:border-[var(--border-strong)] focus:bg-[#fbfbf9] focus:shadow-[0_0_0_3px_rgba(17,23,20,0.04)] disabled:cursor-not-allowed disabled:bg-[var(--surface-panel-muted)] disabled:text-[var(--text-tertiary)]"
                  />
                </label>
              </div>
            ) : null}

            {isAdmin && installMode === "override" ? (
              <div className="mt-4 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h4 className="text-sm font-semibold text-[var(--text-primary)]">
                      {t("projectSettings.skills.manualOverrideTitle")}
                    </h4>
                    <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                      {t("projectSettings.skills.manualOverrideDescription")}
                    </p>
                  </div>
                  <Chip tone="warning">{t("projectSettings.skills.auditLogged")}</Chip>
                </div>
                <div className="mt-4 grid gap-3 md:grid-cols-2">
                  <TextField
                    label={t("projectSettings.skills.overrideSkillName")}
                    value={overrideSkillName}
                    onChange={(event) => setOverrideSkillName(event.target.value)}
                    placeholder="skill-name"
                  />
                  <TextField
                    label={t("projectSettings.skills.overrideVersion")}
                    value={overrideVersion}
                    onChange={(event) => setOverrideVersion(event.target.value)}
                    placeholder="1.0.0"
                  />
                </div>
                <div className="mt-3 grid gap-3 md:grid-cols-[11rem_1fr]">
                  <SelectField
                    label={t("projectSettings.skills.overrideSource")}
                    value={overrideSource}
                    onChange={(event) => setOverrideSource(event.target.value as "builtin" | "project-local")}
                    options={[
                      { value: "builtin", label: t("projectSettings.skills.source.builtin") },
                      { value: "project-local", label: t("projectSettings.skills.source.project-local") },
                    ]}
                  />
                  <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3 text-xs leading-5 text-[var(--text-secondary)]">
                    {t("projectSettings.skills.overrideSourceHelper")}
                  </div>
                </div>
                <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                  <p className="text-xs leading-5 text-[var(--text-tertiary)]">
                    {t("projectSettings.skills.manualOverrideHelper")}
                  </p>
                  <Button
                    variant="primary"
                    disabled={
                      installMutation.isPending
                      || !selectedTarget
                      || overrideReason.trim().length === 0
                      || overrideSkillName.trim().length === 0
                    }
                    onClick={() => {
                      setSaveNotice(null);
                      setInstallNotice(null);
                      setInstallConflict(null);
                      installMutation.mutate({
                        skillName: overrideSkillName.trim(),
                        version: overrideVersion.trim() || null,
                        source: overrideSource,
                        runtimeName: runtimeName.trim() || null,
                      });
                    }}
                  >
                    {selectedTargetRole === "keeper"
                      ? t("projectSettings.skills.installCustomToKeeper")
                      : t("projectSettings.skills.installCustomToScout", { scout: selectedTarget?.label ?? t("projectSettings.skills.target.scout") })}
                  </Button>
                </div>
              </div>
            ) : null}

            <div className="mt-4 space-y-3">
              {installCatalogs[selectedTargetRole].length > 0 ? installCatalogs[selectedTargetRole].map((item) => (
                <InstallCatalogItemCard
                  key={`${selectedTargetRole}-${item.skill_name}-${item.version}-${item.source}`}
                  item={item}
                  targetRole={selectedTargetRole}
                  installLabel={
                    selectedTargetRole === "keeper"
                      ? t("projectSettings.skills.installToKeeper")
                      : t("projectSettings.skills.installToScout", { scout: selectedTarget?.label ?? t("projectSettings.skills.target.scout") })
                  }
                  disabled={
                    installMutation.isPending
                    || !selectedTarget
                    || (installMode === "override" && isAdmin && overrideReason.trim().length === 0)
                  }
                  alreadyInstalled={isTemplateInstalled(activeManagedAssignments, item.skill_name)}
                  onInstall={() => {
                    setSaveNotice(null);
                    setInstallNotice(null);
                    setInstallConflict(null);
                    installMutation.mutate({
                      skillName: item.skill_name,
                      source: item.source,
                      runtimeName: runtimeName.trim() || null,
                    });
                  }}
                />
              )) : (
                <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3 text-sm text-[var(--text-secondary)]">
                  {selectedTargetRole === "scout" && !selectedScout
                    ? t("projectSettings.skills.noTargets")
                    : t("projectSettings.skills.catalogEmpty")}
                </div>
              )}
            </div>

            <div className="mt-4 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <h4 className="text-sm font-semibold text-[var(--text-primary)]">
                    {t("projectSettings.skills.manageTitle")}
                  </h4>
                  <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                    {t("projectSettings.skills.manageDescription")}
                  </p>
                </div>
                <Chip tone="neutral">{selectedTarget?.label ?? t(`projectSettings.skills.target.${selectedTargetRole}` as const)}</Chip>
              </div>

              <div className="mt-4 grid gap-3 md:grid-cols-2">
                <SelectField
                  label={t("projectSettings.skills.selectedInstalledSkill")}
                  value={effectiveManagedSkillName}
                  onChange={(event) => setSelectedManagedSkillName(event.target.value)}
                  options={activeManagedAssignments.map((assignment) => ({
                    value: assignment.name,
                    label: `${formatSkillAssignmentLabel(assignment)} · ${formatSkillAssignmentSourceLabel(assignment.source, t)}`,
                  }))}
                  helperText={
                    selectedTargetRole === "scout" && !selectedScout
                      ? t("projectSettings.skills.noTargets")
                      : activeManagedAssignments.length === 0
                        ? t("projectSettings.skills.noInstalledSkills")
                        : undefined
                  }
                />
                <TextField
                  label={t("projectSettings.skills.upgradeVersion")}
                  value={upgradeTargetVersion}
                  onChange={(event) => setUpgradeTargetVersion(event.target.value)}
                  placeholder={t("projectSettings.skills.upgradeVersionPlaceholder")}
                  helperText={selectedManagedAssignment
                    ? t("projectSettings.skills.currentPinnedHelper", {
                        version: selectedManagedVersion,
                        source: formatSkillAssignmentSourceLabel(selectedManagedSource, t),
                      })
                    : undefined}
                />
              </div>

              {selectedManagedAssignment ? (
                <div className="mt-3 rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3">
                  <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                    {t("projectSettings.skills.currentAssignmentTitle")}
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <Chip tone="accent">{selectedManagedAssignment.name}</Chip>
                    {selectedManagedAssignment.template_name && selectedManagedAssignment.template_name !== selectedManagedAssignment.name ? (
                      <Chip tone="info">{t("projectSettings.skills.templateLabel", { template: selectedManagedAssignment.template_name })}</Chip>
                    ) : null}
                    <Chip tone="neutral">{t("projectSettings.skills.currentVersionLabel", { version: selectedManagedVersion })}</Chip>
                    <Chip tone={selectedManagedSource === "project-local" ? "info" : "neutral"}>
                      {formatSkillAssignmentSourceLabel(selectedManagedSource, t)}
                    </Chip>
                    {selectedManagedAssignment.local_state ? (
                      <Chip tone={selectedManagedAssignment.local_state === "dirty" ? "warning" : selectedManagedAssignment.local_state === "missing" ? "danger" : "success"}>
                        {t(`projectSettings.skills.localState.${selectedManagedAssignment.local_state}` as const)}
                      </Chip>
                    ) : null}
                    {upgradeTargetVersion.trim().length > 0 ? (
                      <>
                        <span className="text-xs font-medium text-[var(--text-tertiary)]" aria-hidden="true">{"->"}</span>
                        <Chip tone={upgradeTargetVersion.trim() === selectedManagedVersion ? "warning" : "success"}>
                          {t("projectSettings.skills.targetVersionLabel", { version: upgradeTargetVersion.trim() })}
                        </Chip>
                      </>
                    ) : null}
                  </div>
                </div>
              ) : null}

              <div className="mt-4 rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h5 className="text-sm font-semibold text-[var(--text-primary)]">
                      {t("projectSettings.skills.editorTitle")}
                    </h5>
                    <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                      {t("projectSettings.skills.editorDescription")}
                    </p>
                  </div>
                  {installedSkillContentQuery.data?.local_path ? (
                    <Chip tone="neutral">
                      {t("projectSettings.skills.editorPathLabel", { path: installedSkillContentQuery.data.local_path })}
                    </Chip>
                  ) : null}
                </div>

                {!selectedManagedAssignment ? (
                  <div className="mt-4 rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3 text-sm text-[var(--text-secondary)]">
                    {t("projectSettings.skills.editorEmpty")}
                  </div>
                ) : !selectedManagedHasEditableLocalCopy ? (
                  <div className="mt-4 rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3 text-sm text-[var(--text-secondary)]">
                    {t("projectSettings.skills.editorUnavailable")}
                  </div>
                ) : installedSkillContentQuery.isPending ? (
                  <div className="mt-4 rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3 text-sm text-[var(--text-secondary)]">
                    {t("projectSettings.skills.editorLoading")}
                  </div>
                ) : installedSkillContentQuery.error instanceof ApiError ? (
                  <div className="mt-4 rounded-[0.9rem] border border-rose-200 bg-rose-50 px-3 py-3 text-sm text-rose-800">
                    {installedSkillContentQuery.error.message}
                  </div>
                ) : installedSkillContentQuery.data ? (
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
                          value={activeInstalledSkillEditorDraft.skillMarkdown}
                          onChange={(event) => setInstalledSkillEditorDraft({
                            ...activeInstalledSkillEditorDraft,
                            skillMarkdown: event.target.value,
                          })}
                          rows={10}
                          className="min-h-[12rem] w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3.5 py-3 font-mono text-xs leading-6 text-[var(--text-primary)] transition outline-none hover:border-[var(--border-strong)] focus:border-[var(--border-strong)] focus:bg-[#fbfbf9] focus:shadow-[0_0_0_3px_rgba(17,23,20,0.04)]"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">
                          {t("projectSettings.skills.editorScriptContent")}
                        </span>
                        <textarea
                          value={activeInstalledSkillEditorDraft.scriptContent}
                          onChange={(event) => setInstalledSkillEditorDraft({
                            ...activeInstalledSkillEditorDraft,
                            scriptContent: event.target.value,
                          })}
                          rows={12}
                          className="min-h-[14rem] w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3.5 py-3 font-mono text-xs leading-6 text-[var(--text-primary)] transition outline-none hover:border-[var(--border-strong)] focus:border-[var(--border-strong)] focus:bg-[#fbfbf9] focus:shadow-[0_0_0_3px_rgba(17,23,20,0.04)]"
                        />
                      </label>
                    </div>
                    <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                      <p className="text-xs leading-5 text-[var(--text-tertiary)]">
                        {t("projectSettings.skills.editorHelper")}
                      </p>
                      <Button
                        variant={editorIsDirty ? "primary" : "secondary"}
                        disabled={
                          updateInstalledContentMutation.isPending
                          || !selectedManagedTargetAgentId
                          || !editorIsDirty
                          || activeInstalledSkillEditorDraft.skillMarkdown.trim().length === 0
                          || activeInstalledSkillEditorDraft.scriptContent.trim().length === 0
                        }
                        onClick={() => {
                          if (!selectedManagedTargetAgentId) {
                            return;
                          }
                          setSaveNotice(null);
                          setInstallNotice(null);
                          setInstallConflict(null);
                          setUpgradeConflict(null);
                          updateInstalledContentMutation.mutate({
                            skillName: effectiveManagedSkillName,
                            targetAgentId: selectedManagedTargetAgentId,
                            skillMarkdown: activeInstalledSkillEditorDraft.skillMarkdown,
                            scriptContent: activeInstalledSkillEditorDraft.scriptContent,
                          });
                        }}
                      >
                        {updateInstalledContentMutation.isPending
                          ? t("projectSettings.skills.editorSaving")
                          : t("projectSettings.skills.editorSave")}
                      </Button>
                    </div>
                  </>
                ) : (
                  <div className="mt-4 rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3 text-sm text-[var(--text-secondary)]">
                    {t("projectSettings.skills.editorEmpty")}
                  </div>
                )}
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs leading-5 text-[var(--text-tertiary)]">
                  {t("projectSettings.skills.manageHelper")}
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="secondary"
                    disabled={
                      removeMutation.isPending
                      || upgradeMutation.isPending
                      || installMutation.isPending
                      || !selectedTarget
                      || effectiveManagedSkillName.length === 0
                      || (installMode === "override" && isAdmin && overrideReason.trim().length === 0)
                    }
                    onClick={() => {
                      setSaveNotice(null);
                      setInstallNotice(null);
                      setInstallConflict(null);
                      setUpgradeConflict(null);
                      removeMutation.mutate({
                        skillName: effectiveManagedSkillName,
                      });
                    }}
                  >
                    {selectedTargetRole === "keeper"
                      ? t("projectSettings.skills.removeFromKeeper")
                      : t("projectSettings.skills.removeFromScout", { scout: selectedTarget?.label ?? t("projectSettings.skills.target.scout") })}
                  </Button>
                  <Button
                    variant="primary"
                    disabled={
                      removeMutation.isPending
                      || upgradeMutation.isPending
                      || installMutation.isPending
                      || !selectedTarget
                      || effectiveManagedSkillName.length === 0
                      || upgradeTargetVersion.trim().length === 0
                      || upgradeTargetVersion.trim() === selectedManagedVersion
                      || (installMode === "override" && isAdmin && overrideReason.trim().length === 0)
                    }
                    onClick={() => {
                      setSaveNotice(null);
                      setInstallNotice(null);
                      setUpgradeConflict(null);
                      upgradeMutation.mutate({
                        skillName: effectiveManagedSkillName,
                        targetVersion: upgradeTargetVersion.trim(),
                      });
                    }}
                  >
                    {selectedTargetRole === "keeper"
                      ? t("projectSettings.skills.upgradeKeeperSkill")
                      : t("projectSettings.skills.upgradeScoutSkill", { scout: selectedTarget?.label ?? t("projectSettings.skills.target.scout") })}
                  </Button>
                </div>
              </div>
            </div>
          </div>
        </div>
        ) : null}

        {isGovernanceMode && policy ? (
        <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h3 className="text-base font-semibold text-[var(--text-primary)]">
                {isAdmin ? t("projectSettings.skills.policyEditorTitle") : t("projectSettings.skills.policySummaryTitle")}
              </h3>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {isAdmin ? t("projectSettings.skills.policyEditorDescription") : t("projectSettings.skills.policySummaryDescription")}
              </p>
            </div>
            {isAdmin ? <Chip tone="warning">{t("projectSettings.skills.auditLogged")}</Chip> : null}
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-2">
            {TARGET_ROLES.map((targetRole) => (
              <div
                key={targetRole}
                className="space-y-3 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4"
              >
                <div className="flex items-center justify-between gap-3">
                  <h4 className="text-sm font-semibold text-[var(--text-primary)]">
                    {t(`projectSettings.skills.target.${targetRole}` as const)}
                  </h4>
                  <Chip tone="neutral">{t("projectSettings.skills.catalogCount", { count: optionCatalogs[targetRole].length })}</Chip>
                </div>
                {visibleActorRoles.map((actorRole) => (
                  <GrantCard
                    key={`${targetRole}-${actorRole}`}
                    actorRole={actorRole}
                    targetRole={targetRole}
                    grant={policy[actorRole][targetRole]}
                    options={optionCatalogs[targetRole]}
                    editable={isAdmin}
                    onToggleAllowAny={(checked) =>
                      updateGrant(actorRole, targetRole, (grant) => ({ ...grant, allow_any: checked }))
                    }
                    onToggleAllowOverride={(checked) =>
                      updateGrant(actorRole, targetRole, (grant) => ({ ...grant, allow_override: checked }))
                    }
                    onToggleSkill={(skillName) =>
                      updateGrant(actorRole, targetRole, (grant) => {
                        const allowedSkills = grant.allowed_skills ?? [];
                        return {
                          ...grant,
                          allowed_skills: allowedSkills.includes(skillName)
                            ? allowedSkills.filter((item) => item !== skillName)
                            : [...allowedSkills, skillName],
                        };
                      })
                    }
                  />
                ))}
              </div>
            ))}
          </div>
        </div>
        ) : null}
      </div>
    </Surface>
  );
}

function AssignmentSummaryCard({
  title,
  items,
  emptyMessage,
  footer,
}: {
  title: string;
  items: InstalledSkillAssignmentInfo[];
  emptyMessage: string;
  footer?: string;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
      <div className="text-sm font-semibold text-[var(--text-primary)]">{title}</div>
      <div className="mt-3 flex flex-wrap gap-2">
        {items.length > 0 ? items.map((item) => (
          <div key={`${item.name}-${item.version}-${item.source}`} className="flex flex-wrap items-center gap-1.5">
            <Chip tone="accent">{formatSkillAssignmentLabel(item)}</Chip>
            <Chip tone={item.source === "project-local" ? "info" : "neutral"}>
              {formatSkillAssignmentSourceLabel(item.source, t)}
            </Chip>
            {item.local_state ? (
              <Chip tone={item.local_state === "dirty" ? "warning" : item.local_state === "missing" ? "danger" : "success"}>
                {t(`projectSettings.skills.localState.${item.local_state}` as const)}
              </Chip>
            ) : null}
          </div>
        )) : (
          <span className="text-sm text-[var(--text-secondary)]">{emptyMessage}</span>
        )}
      </div>
      {footer ? <p className="mt-3 text-xs text-[var(--text-tertiary)]">{footer}</p> : null}
    </div>
  );
}

function CatalogSummaryCard({
  title,
  actorRole,
  items,
  isPending,
  error,
}: {
  title: string;
  actorRole: ActorRole;
  items: ProjectSkillCatalogItem[];
  isPending: boolean;
  error: unknown;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
      <div className="flex items-center justify-between gap-3">
        <div className="text-sm font-semibold text-[var(--text-primary)]">{title}</div>
        <Chip tone="neutral">{t(`projectSettings.skills.role.${actorRole}` as const)}</Chip>
      </div>
      <div className="mt-3 space-y-3">
        {isPending ? (
          <div className="text-sm text-[var(--text-secondary)]">{t("projectSettings.skills.loading")}</div>
        ) : error ? (
          <div className="rounded-[0.9rem] border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
            {error instanceof ApiError ? error.message : t("projectSettings.skills.failed")}
          </div>
        ) : items.length > 0 ? (
          items.map((item) => <CatalogListItem key={`${item.skill_name}-${item.version}-${item.source}`} item={item} />)
        ) : (
          <div className="text-sm text-[var(--text-secondary)]">{t("projectSettings.skills.catalogEmpty")}</div>
        )}
      </div>
    </div>
  );
}

function CatalogListItem({ item }: { item: ProjectSkillCatalogItem }) {
  const { t } = useDashboardLanguage();

  return (
    <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold text-[var(--text-primary)]">{item.skill_name}</span>
        <Chip tone="neutral">{item.version}</Chip>
        <Chip tone={item.source === "project-local" ? "info" : "neutral"}>
          {item.source === "project-local" ? t("projectSettings.skills.source.project-local") : t("projectSettings.skills.source.builtin")}
        </Chip>
      </div>
      <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{item.description}</p>
    </div>
  );
}

function InstallCatalogItemCard({
  item,
  targetRole,
  installLabel,
  disabled,
  alreadyInstalled,
  onInstall,
}: {
  item: ProjectSkillCatalogItem;
  targetRole: TargetAgentRole;
  installLabel: string;
  disabled: boolean;
  alreadyInstalled: boolean;
  onInstall: () => void;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold text-[var(--text-primary)]">{item.skill_name}</span>
            <Chip tone="neutral">{item.version}</Chip>
            <Chip tone={item.source === "project-local" ? "info" : "neutral"}>
              {item.source === "project-local" ? t("projectSettings.skills.source.project-local") : t("projectSettings.skills.source.builtin")}
            </Chip>
            <Chip tone="neutral">{t(`projectSettings.skills.target.${targetRole}` as const)}</Chip>
          </div>
          <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{item.description}</p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {alreadyInstalled ? <Chip tone="accent">{t("projectSettings.skills.alreadyInstalled")}</Chip> : null}
          <Button variant={alreadyInstalled ? "secondary" : "primary"} onClick={onInstall} disabled={disabled}>
            {alreadyInstalled ? t("projectSettings.skills.installed") : installLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}

function GrantCard({
  actorRole,
  targetRole,
  grant,
  options,
  editable,
  onToggleAllowAny,
  onToggleAllowOverride,
  onToggleSkill,
}: {
  actorRole: ActorRole;
  targetRole: TargetAgentRole;
  grant: ProjectSkillInstallGrantInfo;
  options: ProjectSkillCatalogItem[];
  editable: boolean;
  onToggleAllowAny: (checked: boolean) => void;
  onToggleAllowOverride: (checked: boolean) => void;
  onToggleSkill: (skillName: string) => void;
}) {
  const { t } = useDashboardLanguage();
  const allowedSkills = grant.allowed_skills ?? [];

  return (
    <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-3.5">
      <div className="flex items-center justify-between gap-3">
        <div className="text-sm font-semibold text-[var(--text-primary)]">
          {t(`projectSettings.skills.role.${actorRole}` as const)}
        </div>
        <Chip tone={grant.allow_any ? "accent" : allowedSkills.length > 0 ? "neutral" : "warning"}>
          {grant.allow_any ? t("projectSettings.skills.anyCompatible") : t("projectSettings.skills.catalogCount", { count: allowedSkills.length })}
        </Chip>
      </div>

      {editable ? (
        <div className="mt-3 space-y-3">
          <CheckboxCard
            checked={grant.allow_any}
            onChange={(event) => onToggleAllowAny(event.target.checked)}
            className="rounded-[0.9rem] px-3 py-2.5"
          >
            <>
              <div className="text-sm font-medium text-[var(--text-primary)]">{t("projectSettings.skills.allowAny")}</div>
              <div className="mt-1 text-xs leading-5 text-[var(--text-tertiary)]">
                {t("projectSettings.skills.allowAnyHelper", { target: t(`projectSettings.skills.target.${targetRole}` as const) })}
              </div>
            </>
          </CheckboxCard>

          <CheckboxCard
            checked={grant.allow_override}
            onChange={(event) => onToggleAllowOverride(event.target.checked)}
            className="rounded-[0.9rem] px-3 py-2.5"
          >
            <>
              <div className="text-sm font-medium text-[var(--text-primary)]">{t("projectSettings.skills.allowOverride")}</div>
              <div className="mt-1 text-xs leading-5 text-[var(--text-tertiary)]">
                {t("projectSettings.skills.allowOverrideHelper")}
              </div>
            </>
          </CheckboxCard>

          {grant.allow_any ? (
            <p className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2 text-xs leading-5 text-[var(--text-secondary)]">
              {t("projectSettings.skills.anyCompatibleDetail", { target: t(`projectSettings.skills.target.${targetRole}` as const) })}
            </p>
          ) : options.length > 0 ? (
            <div className="space-y-2">
              <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("projectSettings.skills.allowedSkills")}
              </div>
              {options.map((item) => {
                const checked = allowedSkills.includes(item.skill_name);
                return (
                  <CheckboxCard
                    key={`${actorRole}-${targetRole}-${item.skill_name}`}
                    checked={checked}
                    onChange={() => onToggleSkill(item.skill_name)}
                    className="rounded-[0.9rem] px-3 py-2.5"
                  >
                    <>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-medium text-[var(--text-primary)]">{item.skill_name}</span>
                        <Chip tone="neutral">{item.version}</Chip>
                      </div>
                      <div className="mt-1 text-xs leading-5 text-[var(--text-tertiary)]">{item.description}</div>
                    </>
                  </CheckboxCard>
                );
              })}
            </div>
          ) : (
            <p className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2 text-xs leading-5 text-[var(--text-secondary)]">
              {t("projectSettings.skills.catalogEmpty")}
            </p>
          )}
        </div>
      ) : (
        <div className="mt-3 space-y-2">
          <div className="flex flex-wrap gap-2">
            <Chip tone={grant.allow_any ? "accent" : "neutral"}>
              {grant.allow_any ? t("projectSettings.skills.allowAny") : t("projectSettings.skills.allowAnyDisabled")}
            </Chip>
            <Chip tone={grant.allow_override ? "warning" : "neutral"}>
              {grant.allow_override ? t("projectSettings.skills.allowOverride") : t("projectSettings.skills.overrideDisabled")}
            </Chip>
          </div>
          {grant.allow_any ? (
            <p className="text-sm text-[var(--text-secondary)]">
              {t("projectSettings.skills.anyCompatibleDetail", { target: t(`projectSettings.skills.target.${targetRole}` as const) })}
            </p>
          ) : allowedSkills.length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {allowedSkills.map((skillName) => <Chip key={`${actorRole}-${targetRole}-${skillName}`} tone="accent">{skillName}</Chip>)}
            </div>
          ) : (
            <p className="text-sm text-[var(--text-secondary)]">{t("projectSettings.skills.noneAllowed")}</p>
          )}
        </div>
      )}
    </div>
  );
}

function cloneSkillPolicyMatrix(matrix: ProjectSkillPolicyInfo["install_grants"]): SkillPolicyDraft {
  return {
    pm: {
      keeper: normalizeGrant(matrix.pm.keeper),
      scout: normalizeGrant(matrix.pm.scout),
    },
    admin: {
      keeper: normalizeGrant(matrix.admin.keeper),
      scout: normalizeGrant(matrix.admin.scout),
    },
    system: {
      keeper: normalizeGrant(matrix.system.keeper),
      scout: normalizeGrant(matrix.system.scout),
    },
  };
}

function normalizeGrant(grant: ProjectSkillInstallGrantInfo): ProjectSkillInstallGrantInfo {
  const seen = new Set<string>();
  const allowedSkills = (grant.allowed_skills ?? []).filter((item) => {
    const trimmed = item.trim();
    if (!trimmed || seen.has(trimmed)) {
      return false;
    }
    seen.add(trimmed);
    return true;
  });
  return {
    allow_any: grant.allow_any,
    allow_override: grant.allow_override,
    allowed_skills: allowedSkills,
  };
}

function isTemplateInstalled(
  assignments: InstalledSkillAssignmentInfo[],
  skillName: string,
): boolean {
  return assignments.some((assignment) => (assignment.template_name ?? assignment.name) === skillName);
}

function normalizeSkillAssignments(
  assignments: InstalledSkillAssignmentInfo[] | undefined,
  fallbackNames: string[],
): InstalledSkillAssignmentInfo[] {
  if (assignments && assignments.length > 0) {
    return assignments;
  }
  return fallbackNames.map((name) => ({
    name,
    version: "latest",
    source: "builtin",
  }));
}

function formatSkillAssignmentLabel(assignment: InstalledSkillAssignmentInfo): string {
  if (assignment.template_name && assignment.template_name !== assignment.name) {
    return `${assignment.name} <- ${assignment.template_name} v${assignment.version}`;
  }
  return `${assignment.name} v${assignment.version}`;
}

function formatSkillAssignmentSourceLabel(
  source: InstalledSkillAssignmentInfo["source"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  return source === "project-local"
    ? t("projectSettings.skills.source.project-local")
    : t("projectSettings.skills.source.builtin");
}

function formatTargetOptionLabel(
  target: SkillTargetOption,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  if (target.role === "keeper") {
    return t("projectSettings.skills.target.keeper");
  }
  return `${target.label} · ${t("projectSettings.skills.target.scout")}`;
}
