"use client";

import { Chip } from "@/components/ui/chip";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ChangeRecord } from "@/types/api";

type SkillAssignmentAuditAction = "install" | "upgrade" | "remove" | "edit";
type SkillAssignmentAuditSource = "builtin" | "project-local";
type SkillAssignmentAuditTarget = "keeper" | "scout";

type SkillAssignmentAuditPayload = {
  action: SkillAssignmentAuditAction;
  targetAgentId: string | null;
  targetAgentRole: SkillAssignmentAuditTarget;
  groupId: string | null;
  skillName: string;
  templateName: string | null;
  requestedVersion: string | null;
  version: string | null;
  source: SkillAssignmentAuditSource | null;
  localPath: string | null;
  localState: "clean" | "dirty" | "missing" | null;
  previousVersion: string | null;
  previousSource: SkillAssignmentAuditSource | null;
  installMode: "catalog" | "override";
  overrideReason: string | null;
  message: string | null;
};

export function SkillAssignmentAuditSummary({
  change,
  compact = false,
}: {
  change: ChangeRecord;
  compact?: boolean;
}) {
  const payload = parseSkillAssignmentAuditPayload(change);
  const { t } = useDashboardLanguage();

  if (!payload) {
    return null;
  }

  return (
    <div className={`rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] ${compact ? "px-3 py-3" : "px-4 py-4"}`}>
      <div className="flex flex-wrap items-center gap-2">
        <Chip tone="accent">{t(`audit.records.skillAction.${payload.action}` as const)}</Chip>
        <Chip tone="neutral">{t(`projectSettings.skills.target.${payload.targetAgentRole}` as const)}</Chip>
        {payload.targetAgentId ? <Chip tone="neutral">{payload.targetAgentId}</Chip> : null}
        <Chip tone={payload.installMode === "override" ? "warning" : "neutral"}>
          {t(`projectSettings.skills.installMode.${payload.installMode}` as const)}
        </Chip>
        {payload.groupId ? <Chip tone="neutral">{t("audit.records.groupIdLabel", { groupId: payload.groupId })}</Chip> : null}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Chip tone="accent">{payload.skillName}</Chip>
        {payload.source ? (
          <Chip tone={payload.source === "project-local" ? "info" : "neutral"}>
            {formatSourceLabel(payload.source, t)}
          </Chip>
        ) : null}
        {payload.templateName && payload.templateName !== payload.skillName ? (
          <Chip tone="info">{t("projectSettings.skills.templateLabel", { template: payload.templateName })}</Chip>
        ) : null}
        {payload.localState ? (
          <Chip tone={payload.localState === "dirty" ? "warning" : payload.localState === "missing" ? "danger" : "success"}>
            {t(`projectSettings.skills.localState.${payload.localState}` as const)}
          </Chip>
        ) : null}
        {payload.previousVersion ? (
          <Chip tone="neutral">{t("audit.records.previousVersionLabel", { version: payload.previousVersion })}</Chip>
        ) : null}
        {payload.version ? (
          <Chip tone={payload.action === "remove" ? "warning" : "success"}>
            {t("audit.records.currentVersionLabel", { version: payload.version })}
          </Chip>
        ) : null}
        {payload.requestedVersion && payload.requestedVersion !== payload.version ? (
          <Chip tone="info">{t("audit.records.requestedVersionLabel", { version: payload.requestedVersion })}</Chip>
        ) : null}
      </div>

      {payload.overrideReason ? (
        <p className="mt-3 text-xs leading-5 text-[var(--text-secondary)]">
          {t("audit.records.overrideReasonLabel", { reason: payload.overrideReason })}
        </p>
      ) : null}
      {payload.message ? (
        <p className="mt-2 text-xs leading-5 text-[var(--text-tertiary)]">
          {payload.message}
        </p>
      ) : null}
    </div>
  );
}

export function parseSkillAssignmentAuditPayload(change: ChangeRecord): SkillAssignmentAuditPayload | null {
  if (!change.diff_content) {
    return null;
  }

  try {
    const parsed = JSON.parse(change.diff_content) as Record<string, unknown>;
    const rawEventType = parsed.event_type;
    if (
      rawEventType !== "skill_assignment_install"
      && rawEventType !== "skill_assignment_upgrade"
      && rawEventType !== "skill_assignment_remove"
      && rawEventType !== "skill_assignment_edit"
    ) {
      return null;
    }
    const rawTargetAgentRole = parsed.target_agent_role;
    const rawSkillName = parsed.skill_name;
    const rawInstallMode = parsed.install_mode;

    if ((rawTargetAgentRole !== "keeper" && rawTargetAgentRole !== "scout") || typeof rawSkillName !== "string" || !rawSkillName) {
      return null;
    }

    return {
      action: rawEventType.replace("skill_assignment_", "") as SkillAssignmentAuditAction,
      targetAgentId: typeof parsed.target_agent_id === "string" && parsed.target_agent_id ? parsed.target_agent_id : null,
      targetAgentRole: rawTargetAgentRole,
      groupId: typeof parsed.group_id === "string" && parsed.group_id ? parsed.group_id : null,
      skillName: rawSkillName,
      templateName: typeof parsed.template_name === "string" && parsed.template_name ? parsed.template_name : null,
      requestedVersion: typeof parsed.requested_version === "string" && parsed.requested_version ? parsed.requested_version : null,
      version: typeof parsed.version === "string" && parsed.version ? parsed.version : null,
      source: parsed.source === "project-local" ? "project-local" : parsed.source === "builtin" ? "builtin" : null,
      localPath: typeof parsed.local_path === "string" && parsed.local_path ? parsed.local_path : null,
      localState: parsed.local_state === "dirty" ? "dirty" : parsed.local_state === "missing" ? "missing" : parsed.local_state === "clean" ? "clean" : null,
      previousVersion: typeof parsed.previous_version === "string" && parsed.previous_version ? parsed.previous_version : null,
      previousSource: parsed.previous_source === "project-local" ? "project-local" : parsed.previous_source === "builtin" ? "builtin" : null,
      installMode: rawInstallMode === "override" ? "override" : "catalog",
      overrideReason: typeof parsed.override_reason === "string" && parsed.override_reason ? parsed.override_reason : null,
      message: typeof parsed.message === "string" && parsed.message ? parsed.message : null,
    };
  } catch {
    return null;
  }
}

function formatSourceLabel(
  source: SkillAssignmentAuditSource,
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  return source === "project-local"
    ? t("projectSettings.skills.source.project-local")
    : t("projectSettings.skills.source.builtin");
}
